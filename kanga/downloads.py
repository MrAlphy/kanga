"""Resumable, persistent download manager.

* Jobs survive restarts (``downloads.json``); unfinished ones resume from the
  ``.part`` file with an HTTP Range request.
* When the source publishes a SHA-256 (Hugging Face LFS does), the finished
  file is verified before it is moved into place.
* One worker thread per job. Big files (models) download one at a time and
  small ones (voices, engines) at most two at a time: USB sticks write far
  slower when several large files are interleaved.
* The network and the drive are decoupled by a bounded in-memory buffer, so a
  USB stick flushing its write cache does not stall the connection.
"""

from __future__ import annotations

import collections
import hashlib
import json
import os
import queue
import threading
import time
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

import requests

from . import paths

MAX_PARALLEL = 2           # small files at once
BIG_FILE = 256 * 1024 ** 2  # bigger than this: one at a time
RETRIES = 6
CHUNK = 1024 * 1024
BUFFER_CHUNKS = 96          # up to ~96 MB in memory while the drive catches up
SPEED_WINDOW = 8.0          # seconds the displayed speed is averaged over

_lock = threading.RLock()
_jobs: dict[str, dict[str, Any]] = {}
_cancel: dict[str, threading.Event] = {}
_on_done: dict[str, Callable[[dict[str, Any]], None]] = {}
# One writer per download: every start / resume / retry gets a new generation, and a
# stale worker (an old retry timer, a pause/resume race) exits instead of writing too.
_generation: dict[str, int] = {}
_discard: set[str] = set()  # cancelled downloads whose .part file the worker removes once it is closed
_workers: dict[str, threading.Thread] = {}


def _launch(job_id: str) -> None:
    with _lock:
        generation = _generation.get(job_id, 0) + 1
        _generation[job_id] = generation
        previous = _workers.get(job_id)

    def work() -> None:
        if previous is not None and previous is not threading.current_thread():
            previous.join(timeout=60)  # let the old writer flush and close the .part file
        _run(job_id, generation)

    thread = threading.Thread(target=work, name=f"dl-{job_id}", daemon=True)
    with _lock:
        _workers[job_id] = thread
    thread.start()
_handlers: dict[str, Callable[[dict[str, Any]], None]] = {}
_slots = threading.Semaphore(MAX_PARALLEL)
_big_slot = threading.Semaphore(1)


class _Writer(threading.Thread):
    """Writes chunks to disk on its own thread so slow drives never block the socket."""

    def __init__(self, path: Path, append: bool) -> None:
        super().__init__(name="dl-writer", daemon=True)
        self.queue: queue.Queue[bytes | None] = queue.Queue(maxsize=BUFFER_CHUNKS)
        self.handle = open(path, "ab" if append else "wb", buffering=8 * 1024 * 1024)  # noqa: SIM115
        self.error: BaseException | None = None
        self.start()

    def run(self) -> None:
        try:
            while (chunk := self.queue.get()) is not None:
                self.handle.write(chunk)
        except BaseException as exc:  # noqa: BLE001 - reported to the downloading thread
            self.error = exc
            while self.queue.get() is not None:  # drain so the producer never blocks forever
                pass
        finally:
            self.handle.close()

    def put(self, chunk: bytes) -> None:
        if self.error:
            raise self.error
        self.queue.put(chunk)

    def finish(self) -> None:
        self.queue.put(None)
        self.join()
        if self.error:
            raise self.error
_loaded = False


def register_handler(kind: str, callback: Callable[[dict[str, Any]], None]) -> None:
    """Post-processing for every finished job of ``kind`` (survives restarts,
    unlike per-call ``on_done`` callbacks)."""
    _handlers[kind] = callback

HTTP = requests.Session()
HTTP.headers.update({"User-Agent": "Kanga"})


def _persist() -> None:
    with _lock:
        snapshot = {k: {kk: vv for kk, vv in v.items() if kk != "speed"}
                    for k, v in _jobs.items()}
    try:
        paths.DOWNLOADS_STATE.parent.mkdir(parents=True, exist_ok=True)
        tmp = paths.DOWNLOADS_STATE.with_suffix(".tmp")
        tmp.write_text(json.dumps(snapshot, indent=2), encoding="utf-8")
        os.replace(tmp, paths.DOWNLOADS_STATE)
    except OSError:
        pass


def load() -> None:
    """Restore jobs from disk. Interrupted jobs are marked ``paused``."""
    global _loaded
    with _lock:
        if _loaded:
            return
        _loaded = True
        try:
            data = json.loads(paths.DOWNLOADS_STATE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        for job_id, job in (data or {}).items():
            if job.get("status") in {"running", "queued", "verifying"}:
                job["status"] = "paused"
                job["interrupted"] = True  # the app quit mid-download
            job["speed"] = 0.0
            _jobs[job_id] = job


def resume_interrupted() -> int:
    """Continue downloads that were cut off when the app last closed
    (not ones the user paused on purpose)."""
    load()
    with _lock:
        pending = [j["id"] for j in _jobs.values() if j.get("interrupted") and j.get("status") == "paused"]
        for job_id in pending:
            _jobs[job_id].pop("interrupted", None)
    for job_id in pending:
        resume(job_id)
    return len(pending)


def list_jobs(kind: str | None = None) -> list[dict[str, Any]]:
    load()
    with _lock:
        jobs = [dict(j) for j in _jobs.values() if kind is None or j.get("kind") == kind]
    return sorted(jobs, key=lambda j: j.get("created", 0), reverse=True)


def get(job_id: str) -> dict[str, Any] | None:
    load()
    with _lock:
        job = _jobs.get(job_id)
        return dict(job) if job else None


def find_active(target: str) -> dict[str, Any] | None:
    load()
    with _lock:
        for job in _jobs.values():
            if job.get("target") == target and job.get("status") in {"queued", "running", "verifying"}:
                return dict(job)
    return None


def start(url: str, target: Path, *, kind: str, label: str, sha256: str = "",
          size: int = 0, meta: dict[str, Any] | None = None,
          on_done: Callable[[dict[str, Any]], None] | None = None,
          job_id: str | None = None) -> dict[str, Any]:
    load()
    existing = find_active(str(target))
    if existing:
        return existing
    job_id = job_id or uuid.uuid4().hex[:12]
    job = {
        "id": job_id, "kind": kind, "label": label, "url": url, "target": str(target),
        "sha256": sha256, "status": "queued", "received": 0, "total": size,
        "percent": 0.0, "speed": 0.0, "eta": 0, "error": "",
        "created": time.time(), "meta": meta or {},
    }
    with _lock:
        _jobs[job_id] = job
        _cancel[job_id] = threading.Event()
        if on_done:
            _on_done[job_id] = on_done
    _persist()
    _launch(job_id)
    return dict(job)


def resume(job_id: str) -> dict[str, Any] | None:
    job = get(job_id)
    if not job or job["status"] not in {"paused", "error", "cancelled"}:
        return job
    with _lock:
        _jobs[job_id].update(status="queued", error="", attempts=0)
        _cancel[job_id] = threading.Event()
    _launch(job_id)
    return get(job_id)


def cancel(job_id: str, *, discard: bool = True) -> bool:
    with _lock:
        job = _jobs.get(job_id)
        if not job:
            return False
        event = _cancel.get(job_id)
        if event:
            event.set()
        if not discard:
            job["status"] = "paused"
        elif job["status"] in {"paused", "error", "queued", "running", "verifying"}:
            job["status"] = "cancelled"
        if discard:
            _discard.add(job_id)
    if discard:
        part = Path(job["target"] + ".part")
        for _ in range(20):  # the worker may still hold the handle for a moment
            try:
                part.unlink(missing_ok=True)
                break
            except OSError:
                time.sleep(0.1)
    _persist()
    return True


def pause(job_id: str) -> bool:
    return cancel(job_id, discard=False)


def remove(job_id: str) -> bool:
    with _lock:
        job = _jobs.get(job_id)
        if not job or job["status"] in {"queued", "running", "verifying"}:
            return False
        del _jobs[job_id]
    _persist()
    return True


def _set(job_id: str, **changes: Any) -> bool:
    with _lock:
        if job_id not in _jobs:
            return False
        _jobs[job_id].update(changes)
    return True


def _sha256(path: Path, job_id: str) -> str:
    digest = hashlib.sha256()
    total = path.stat().st_size or 1
    done = 0
    with open(path, "rb") as handle:
        while chunk := handle.read(CHUNK * 4):
            if _cancel.get(job_id) and _cancel[job_id].is_set():
                raise InterruptedError
            digest.update(chunk)
            done += len(chunk)
            _set(job_id, percent=round(done * 100 / total, 1))
    return digest.hexdigest()


def _run(job_id: str, generation: int = 0) -> None:
    stop = _cancel[job_id]
    big = int((get(job_id) or {}).get("total") or 0) >= BIG_FILE
    slot = _big_slot if big else _slots
    slot.acquire()
    try:
        if stop.is_set() or (generation and _generation.get(job_id) != generation):
            return  # paused / cancelled meanwhile, or a newer worker owns this download
        job = get(job_id)
        assert job is not None
        target = Path(job["target"])
        part = Path(job["target"] + ".part")
        target.parent.mkdir(parents=True, exist_ok=True)
        received = part.stat().st_size if part.exists() else 0
        headers = {"Range": f"bytes={received}-"} if received else {}
        _set(job_id, status="running", received=received, error="")
        with HTTP.get(job["url"], stream=True, timeout=(15, 60), headers=headers,
                      allow_redirects=True) as response:
            if response.status_code == 416 and received:
                pass  # already complete on disk
            elif response.status_code not in (200, 206):
                raise RuntimeError(f"HTTP {response.status_code}")
            else:
                if response.status_code == 200:
                    received = 0
                length = int(response.headers.get("content-length") or 0)
                total = received + length if length else int(job.get("total") or 0)
                _set(job_id, total=total)
                samples: collections.deque[tuple[float, int]] = collections.deque([(time.time(), received)])
                last_report = last_persist = time.time()
                writer = _Writer(part, append=bool(received))
                try:
                    for chunk in response.iter_content(chunk_size=CHUNK):
                        if stop.is_set():
                            raise InterruptedError
                        if not chunk:
                            continue
                        writer.put(chunk)
                        received += len(chunk)
                        now = time.time()
                        if now - last_report >= 0.5:
                            last_report = now
                            samples.append((now, received))
                            while len(samples) > 2 and now - samples[0][0] > SPEED_WINDOW:
                                samples.popleft()
                            span = now - samples[0][0]
                            speed = (received - samples[0][1]) / span if span > 0 else 0.0
                            eta = int((total - received) / speed) if speed and total else 0
                            _set(job_id, speed=round(speed / 1024 ** 2, 1), eta=eta, received=received,
                                 percent=round(received * 100 / total, 1) if total else 0.0)
                        if now - last_persist > 5:
                            _persist()
                            last_persist = now
                finally:
                    writer.finish()  # everything received is on disk before we verify or resume
                _set(job_id, received=received, percent=round(received * 100 / total, 1) if total else 0.0)
        if job.get("sha256"):
            _set(job_id, status="verifying", percent=0.0, speed=0.0)
            if _sha256(part, job_id) != job["sha256"].lower():
                part.unlink(missing_ok=True)
                raise RuntimeError("checksum mismatch - the download was corrupted, retry")
        os.replace(part, target)
        _set(job_id, status="done", percent=100.0, speed=0.0, eta=0, finished=time.time(), attempts=0, error="")
        callback = _on_done.pop(job_id, None) or _handlers.get(job.get("kind", ""))
        if callback:
            try:
                callback(get(job_id) or {})
            except Exception as exc:  # noqa: BLE001
                _set(job_id, status="error", error=f"post-install: {exc}"[:300])
    except InterruptedError:
        with _lock:
            if _jobs[job_id]["status"] not in {"paused", "cancelled"}:
                _jobs[job_id]["status"] = "cancelled"
            _jobs[job_id]["speed"] = 0.0
    except requests.RequestException as exc:
        # Flaky Wi-Fi, DNS hiccups, a laptop waking up: retry with backoff and
        # resume from the partial file instead of failing the whole download.
        attempts = int((get(job_id) or {}).get("attempts", 0)) + 1
        if attempts <= RETRIES and not stop.is_set():
            delay = min(60, 2 ** attempts)
            _set(job_id, status="queued", attempts=attempts, speed=0.0,
                 error=f"network problem - retrying in {delay}s ({attempts}/{RETRIES})")
            def retry(expected: int = generation, event: threading.Event = stop) -> None:
                if not event.is_set() and _generation.get(job_id) == expected:
                    _launch(job_id)

            timer = threading.Timer(delay, retry)
            timer.daemon = True
            timer.start()
        else:
            _set(job_id, status="error", error=str(exc)[:300], speed=0.0)
    except Exception as exc:  # noqa: BLE001
        _set(job_id, status="error", error=str(exc)[:300], speed=0.0)
    finally:
        slot.release()
        if job_id in _discard:  # cancelled: the writer is closed now, so the part file can go
            _discard.discard(job_id)
            part_file = Path(str((get(job_id) or {}).get("target", "")) + ".part")
            for _ in range(50):
                try:
                    part_file.unlink(missing_ok=True)
                    break
                except OSError:
                    time.sleep(0.2)
        _persist()
