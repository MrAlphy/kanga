"""Shared helpers for engine processes: ports, GitHub release installs,
crash-safe lifetime (Windows job object) and log capture."""

from __future__ import annotations

import atexit
import ctypes
import os
import platform
import re
import shutil
import socket
import subprocess
import sys
import threading
import zipfile
from collections import deque
from pathlib import Path
from typing import Any

import requests

from .. import downloads, paths

NO_WINDOW = 0x08000000 if os.name == "nt" else 0
_job = None
_children: list[subprocess.Popen] = []


def port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.settimeout(0.3)
        return probe.connect_ex(("127.0.0.1", port)) != 0


def free_port(preferred: int) -> int:
    return next((p for p in range(preferred, preferred + 60) if port_free(p)), preferred)


def healthy(url: str, timeout: float = 1.0) -> bool:
    try:
        return requests.get(url, timeout=timeout).status_code == 200
    except requests.RequestException:
        return False


class LogBuffer:
    def __init__(self, size: int = 500) -> None:
        self.lines: deque[str] = deque(maxlen=size)

    def pump(self, stream) -> None:
        def run() -> None:
            for raw in iter(stream.readline, b""):
                line = raw.decode("utf-8", "replace").rstrip()
                if line:
                    self.lines.append(line)
            stream.close()

        threading.Thread(target=run, daemon=True).start()

    def tail(self, n: int = 120) -> list[str]:
        return list(self.lines)[-n:]


def spawn(command: list[str], cwd: Path, log: LogBuffer, env: dict[str, str] | None = None) -> subprocess.Popen:
    proc = subprocess.Popen(command, cwd=str(cwd), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            stdin=subprocess.DEVNULL, creationflags=NO_WINDOW,
                            env={**os.environ, **(env or {})})
    _attach(proc)
    _children.append(proc)
    log.pump(proc.stdout)
    return proc


def stop(proc: subprocess.Popen | None, timeout: float = 8) -> None:
    if proc and proc.poll() is None:
        try:
            proc.terminate()
            proc.wait(timeout=timeout)
        except Exception:  # noqa: BLE001
            try:
                proc.kill()
            except Exception:  # noqa: BLE001
                pass


@atexit.register
def _stop_all() -> None:
    for proc in _children:
        stop(proc, 3)


def _attach(proc: subprocess.Popen) -> None:
    if _job is not None:
        try:
            ctypes.windll.kernel32.AssignProcessToJobObject(_job, int(proc._handle))  # type: ignore[attr-defined]
        except Exception:  # noqa: BLE001
            pass


if sys.platform == "win32":
    try:
        from ctypes import wintypes

        _k32 = ctypes.windll.kernel32
        _k32.CreateJobObjectW.restype = wintypes.HANDLE
        _k32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        _k32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p,
                                                 wintypes.DWORD]

        class _Basic(ctypes.Structure):
            _fields_ = [("a", ctypes.c_int64), ("b", ctypes.c_int64), ("LimitFlags", wintypes.DWORD),
                        ("c", ctypes.c_size_t), ("d", ctypes.c_size_t), ("e", wintypes.DWORD),
                        ("f", ctypes.c_size_t), ("g", wintypes.DWORD), ("h", wintypes.DWORD)]

        class _Ext(ctypes.Structure):
            _fields_ = [("Basic", _Basic), ("Io", ctypes.c_uint64 * 6), ("p", ctypes.c_size_t),
                        ("j", ctypes.c_size_t), ("pp", ctypes.c_size_t), ("pj", ctypes.c_size_t)]

        _job = _k32.CreateJobObjectW(None, None)
        _info = _Ext()
        _info.Basic.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        _k32.SetInformationJobObject(_job, 9, ctypes.byref(_info), ctypes.sizeof(_info))
    except Exception:  # noqa: BLE001
        _job = None


# ---------------------------------------------------------------------------
# GitHub release installs (llama.cpp, stable-diffusion.cpp)
# ---------------------------------------------------------------------------

def platform_tags() -> tuple[str, str]:
    system = {"Windows": "win", "Darwin": "macos", "Linux": "ubuntu"}.get(platform.system(), "ubuntu")
    arch = "arm64" if platform.machine().lower() in {"arm64", "aarch64"} else "x64"
    return system, arch


def find_release_asset(repo: str, patterns: list[str], pinned: str = "") -> dict[str, Any]:
    releases: list[dict[str, Any]] = []
    if pinned:
        response = requests.get(f"https://api.github.com/repos/{repo}/releases/tags/{pinned}", timeout=20)
        if response.status_code == 200:
            releases.append(response.json())
    if not releases:
        response = requests.get(f"https://api.github.com/repos/{repo}/releases", params={"per_page": 8},
                                timeout=20)
        response.raise_for_status()
        releases = response.json()
    for pattern in patterns:
        rx = re.compile(pattern, re.IGNORECASE)
        for release in releases:
            for asset in release.get("assets", []):
                if rx.search(asset.get("name", "")):
                    return {"name": asset["name"], "url": asset["browser_download_url"],
                            "size": int(asset.get("size") or 0), "tag": release.get("tag_name", ""),
                            "sha256": str(asset.get("digest", "")).removeprefix("sha256:")}
    raise RuntimeError(f"no release asset for {repo}")


def unpack(archive: Path, dest: Path) -> None:
    """Extract a .zip, .tar.gz or .tar.xz (engine builds differ per platform)."""
    name = archive.name.lower()
    if name.endswith(".zip"):
        with zipfile.ZipFile(archive) as bundle:
            bundle.extractall(dest)
    else:
        import tarfile

        with tarfile.open(archive) as bundle:
            bundle.extractall(dest, filter="data")


def make_runnable(folder: Path) -> None:
    """zip loses the executable bit and macOS quarantines downloaded binaries:
    fix both so the engines start on macOS and Linux."""
    if os.name == "nt" or not folder.exists():
        return
    for file in folder.rglob("*"):
        if file.is_file() and not file.is_symlink():
            try:
                with file.open("rb") as handle:
                    head = handle.read(4)
            except OSError:
                continue
            # ELF, Mach-O (both byte orders, fat binaries) and scripts
            if head[:4] in {b"\x7fELF", b"\xcf\xfa\xed\xfe", b"\xce\xfa\xed\xfe", b"\xca\xfe\xba\xbe"} \
                    or head[:2] == b"#!" or file.suffix in {".so", ".dylib"}:
                file.chmod(file.stat().st_mode | 0o755)
    if sys.platform == "darwin":
        subprocess.run(["xattr", "-dr", "com.apple.quarantine", str(folder)], capture_output=True, check=False)


def install_zip(job: dict[str, Any], target: Path) -> None:
    """downloads.py post-processing: unpack ``job['target']`` into ``target``."""
    archive = Path(job["target"])
    staging = target.with_name(target.name + ".new")
    shutil.rmtree(staging, ignore_errors=True)
    unpack(archive, staging)
    # flatten a single top-level folder
    entries = list(staging.iterdir())
    if len(entries) == 1 and entries[0].is_dir():
        inner = entries[0]
        for item in inner.iterdir():
            shutil.move(str(item), staging / item.name)
        inner.rmdir()
    if target.exists():
        # keep extra files (e.g. a CUDA runtime added later) by merging
        for item in staging.iterdir():
            dest = target / item.name
            if dest.is_dir():
                shutil.rmtree(dest, ignore_errors=True)
            elif dest.exists():
                dest.unlink()
            shutil.move(str(item), dest)
        shutil.rmtree(staging, ignore_errors=True)
    else:
        os.replace(staging, target)
    (target / "BUILD").write_text(str(job.get("meta", {}).get("tag", "")), "utf-8")
    make_runnable(target)
    archive.unlink(missing_ok=True)


def find_binary(root: Path, name: str) -> Path | None:
    exe = name + (".exe" if os.name == "nt" else "")
    if not root.is_dir():
        return None
    for candidate in sorted(root.rglob(exe)):
        return candidate
    return None


def build_tag(root: Path) -> str:
    try:
        return (root / "BUILD").read_text("utf-8").strip()
    except OSError:
        return ""


def start_install(repo: str, patterns: list[str], kind: str, label: str, pinned: str = "") -> dict[str, Any]:
    for job in downloads.list_jobs(kind):
        if job["status"] in {"queued", "running", "verifying"}:
            return {"ok": True, "job": job}
        if job["status"] == "paused":
            return {"ok": True, "job": downloads.resume(job["id"])}
    asset = find_release_asset(repo, patterns, pinned)
    job = downloads.start(asset["url"], paths.DOWNLOADS_DIR / asset["name"], kind=kind,
                          label=f"{label} {asset['tag']}", sha256=asset["sha256"], size=asset["size"],
                          meta={"tag": asset["tag"]})
    return {"ok": True, "job": job}
