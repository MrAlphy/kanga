"""Text intelligence: a managed llama.cpp server for local GGUF models, plus
pass-through to Ollama, LM Studio or any OpenAI-compatible API.

Every caller talks to :func:`chat` / :func:`complete`; which backend answers is
a setting. The local server is started on demand with the optimizer's plan for
*this* computer, and the measured speed is stored per host on the drive.
"""

from __future__ import annotations

import json
import re
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import requests

from .. import downloads, gguf, hardware, optimizer, paths, settings
from . import procs

REPO = "ggml-org/llama.cpp"
PINNED = "b12780"
_INTEGRATED = re.compile(
    r"intel\(r\) (uhd|hd|iris)|intel .*graphics$|radeon\(tm\) graphics|radeon graphics|"
    r"vega \d+ graphics|llvmpipe|microsoft basic", re.IGNORECASE)

_lock = threading.RLock()
_proc = None
_state: dict[str, Any] = {"model": "", "port": 0, "plan": None, "error": "", "loading": False}
log = procs.LogBuffer()
_devices: list[dict[str, Any]] | None = None


# ---------------------------------------------------------------------------
# runtime install
# ---------------------------------------------------------------------------

def binary() -> Path | None:
    return procs.find_binary(paths.LLAMA_DIR, "llama-server")


def install() -> dict[str, Any]:
    if binary():
        return {"ok": True, "installed": True}
    system, arch = procs.platform_tags()
    patterns = {
        "win": [rf"-bin-win-vulkan-{arch}\.zip$", rf"-bin-win-cpu-{arch}\.zip$"],
        "macos": [rf"-bin-macos-{arch}\.(zip|tar\.gz)$"],
        "ubuntu": [rf"-bin-ubuntu-vulkan-{arch}\.(zip|tar\.gz)$", rf"-bin-ubuntu-{arch}\.(zip|tar\.gz)$"],
    }[system]
    try:
        return {**procs.start_install(REPO, patterns, "llama-runtime", "llama.cpp", PINNED),
                "installed": False}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": "network.failed", "detail": str(exc)[:200]}


def _on_runtime(job: dict[str, Any]) -> None:
    global _devices
    stop()
    procs.install_zip(job, paths.LLAMA_DIR)
    _devices = None


# ---------------------------------------------------------------------------
# devices
# ---------------------------------------------------------------------------

def devices() -> list[dict[str, Any]]:
    global _devices
    if _devices is not None:
        return _devices
    exe = binary()
    if exe is None:
        return []
    import subprocess

    try:
        out = subprocess.run([str(exe), "--list-devices"], capture_output=True, text=True, timeout=30,
                             cwd=str(exe.parent), creationflags=procs.NO_WINDOW)
        text = out.stdout + out.stderr
    except (OSError, subprocess.SubprocessError):
        return []
    found = []
    for m in re.finditer(r"^\s*(\w+\d+):\s*(.+?)\s*\((\d+) MiB,\s*(\d+) MiB free\)", text, re.MULTILINE):
        found.append({"id": m.group(1), "name": m.group(2), "total_mb": int(m.group(3)),
                      "free_mb": int(m.group(4)), "integrated": bool(_INTEGRATED.search(m.group(2)))})
    _devices = found
    return found


def pick_device(found: list[dict[str, Any]]) -> str:
    discrete = [d for d in found if not d["integrated"]]
    if discrete:
        return max(discrete, key=lambda d: d["total_mb"])["id"]
    return "none" if found else ""


# ---------------------------------------------------------------------------
# models on the drive
# ---------------------------------------------------------------------------

def local_models() -> list[dict[str, Any]]:
    out = []
    if not paths.LLM_DIR.is_dir():
        return out
    for file in paths.LLM_DIR.rglob("*.gguf"):
        if re.search(r"-0000[2-9]-of-\d+\.gguf$", file.name) or not gguf.complete(file):
            continue  # later parts of a split model, or a split model still downloading
        meta = gguf.read_metadata(file)
        if not meta or not gguf.is_chat_model(file, meta):
            continue
        rel = str(file.relative_to(paths.LLM_DIR)).replace("\\", "/")
        projector = find_projector(file)
        out.append({
            "id": rel, "file": file.name, "name": meta.get("basename") or meta.get("name") or file.stem,
            "size_gb": round(meta["size_bytes"] / optimizer.GB, 2), "quant": meta.get("quant", ""),
            "architecture": meta.get("architecture"), "context_length": meta.get("context_length"),
            "parameters": meta.get("parameters"), "size_label": meta.get("size_label"),
            "vision": projector is not None, "modified": file.stat().st_mtime,
        })
    out.sort(key=lambda m: m["modified"], reverse=True)
    return out


def find_projector(model: Path) -> Path | None:
    for candidate in model.parent.glob("*.gguf"):
        if candidate != model and gguf.is_projector(candidate):
            return candidate
    return None


def model_path(model_id: str) -> Path | None:
    if not model_id:
        return None
    candidate = (paths.LLM_DIR / model_id).resolve()
    return candidate if paths.within(paths.LLM_DIR, candidate) and candidate.is_file() else None


_SPECIALISTS = ("hy-mt", "-mt-", "translator", "embed", "rerank")


def host_score(model_id: str) -> float:
    """How well a model suits *this* computer: bigger is smarter, but only
    while it runs fast (fully on the GPU, or MoE with experts in RAM)."""
    path = model_path(model_id)
    if path is None:
        return -1e9
    meta = gguf.read_metadata(path)
    plan = optimizer.plan(meta, settings.load()["llm_profile"], hardware.snapshot())
    size = meta.get("size_bytes", 0) / optimizer.GB
    if not plan.fits:
        return -1e6 - size
    if plan.device == "gpu":
        return 1000 + size * 10 + min(plan.ctx, 131072) / 16384
    if plan.device == "moe_offload":
        return 900 + size * 5
    if plan.device == "partial":
        return 400 + size
    return 300 - size * 10  # CPU only: smaller is faster


def best_for_host() -> str:
    models = [m for m in local_models() if not any(s in m["id"].lower() for s in _SPECIALISTS)]
    if not models:
        models = local_models()
    if not models:
        return ""
    return max(models, key=lambda m: host_score(m["id"]))["id"]


def default_model() -> str:
    """The user's choice when it runs well on this computer; otherwise the best
    model on the drive for this computer. A Kanga drive moves between PCs, so a
    9B model chosen on a gaming laptop must not crawl on an office PC."""
    chosen = settings.load()["llm_model"]
    if model_path(chosen):
        if host_score(chosen) >= 900:
            return chosen
        best = best_for_host()
        return best if host_score(best) > host_score(chosen) else chosen
    return best_for_host()


# ---------------------------------------------------------------------------
# host profiles (tuned plans + measured speed, per computer)
# ---------------------------------------------------------------------------

def _host_file() -> Path:
    return paths.HOSTS_DIR / f"{hardware.fingerprint()}.json"


def host_profile() -> dict[str, Any]:
    try:
        return json.loads(_host_file().read_text("utf-8"))
    except (OSError, ValueError):
        hw = hardware.snapshot()
        return {"host": hardware.fingerprint(hw), "gpu": hw.best_gpu.name if hw.best_gpu else "",
                "models": {}}


def _save_host(profile: dict[str, Any]) -> None:
    paths.HOSTS_DIR.mkdir(parents=True, exist_ok=True)
    _host_file().write_text(json.dumps(profile, indent=2), "utf-8")


def plan_for(model_id: str, profile: str | None = None, ctx_override: int | None = None,
             live: bool = False) -> dict[str, Any]:
    path = model_path(model_id)
    if path is None:
        return {}
    meta = gguf.read_metadata(path)
    prefs = settings.load()
    p = optimizer.plan(meta, profile or prefs["llm_profile"], hardware.snapshot(),
                       ctx_override or 0,  # the context is always chosen automatically
                       live=live)
    return {"meta": meta, "plan": p.to_dict(), "max_context": optimizer.max_context_table(meta),
            "measured": host_profile()["models"].get(model_id, {})}


# ---------------------------------------------------------------------------
# lifecycle
# ---------------------------------------------------------------------------

def state() -> dict[str, Any]:
    alive = bool(_proc and _proc.poll() is None)
    return {"installed": binary() is not None, "build": procs.build_tag(paths.LLAMA_DIR),
            "running": alive and not _state["loading"], "loading": _state["loading"],
            "model": _state["model"], "plan": _state["plan"], "error": _state["error"],
            "port": _state["port"]}


def base_url() -> str:
    return f"http://127.0.0.1:{_state['port']}/v1"


def start(model_id: str = "", wait: float = 300) -> dict[str, Any]:
    global _proc
    exe = binary()
    if exe is None:
        install()
        return {"ok": False, "reason": "runtime_missing"}
    model_id = model_id or default_model()
    path = model_path(model_id)
    if path is None:
        return {"ok": False, "reason": "no_model"}
    with _lock:
        if _proc and _proc.poll() is None and _state["model"] == model_id \
                and procs.healthy(f"http://127.0.0.1:{_state['port']}/health"):
            return {"ok": True, **state()}
        joining = bool(_proc and _proc.poll() is None and _state["model"] == model_id and _state.get("loading"))
    if joining:
        # Another request is already loading this model: wait for it instead of restarting it.
        proc, port = _proc, _state["port"]
        deadline = time.time() + wait
        while time.time() < deadline and proc is _proc and proc.poll() is None:
            if procs.healthy(f"http://127.0.0.1:{port}/health"):
                return {"ok": True, **state(), "running": True, "loading": False}
            time.sleep(0.4)
        if proc is _proc and proc.poll() is None:
            return {"ok": False, "reason": "timeout"}
    with _lock:
        if _proc and _proc.poll() is None and _state["model"] == model_id \
                and procs.healthy(f"http://127.0.0.1:{_state['port']}/health"):
            return {"ok": True, **state()}
        stop()
        from . import gpu

        gpu.make_room_for("llm")
        info = plan_for(model_id, live=True)  # measured free VRAM, after the old model was unloaded
        plan = optimizer.Plan(**info["plan"])
        if not plan.fits:  # would not fit even with layers in system RAM ("-c 0" would mean the full context)
            _state["error"] = "llm.oom"
            return {"ok": False, "reason": "oom"}
        port = procs.free_port(8181)
        cmd = [str(exe), "-m", str(path), "--host", "127.0.0.1", "--port", str(port), "-np", "1",
               "--reasoning", "off", "--no-webui", "--jinja", "--alias", path.stem, "--fit", "on",
               *optimizer.server_args(plan)]
        device = pick_device(devices())
        if device:
            cmd += ["--device", device]
        projector = find_projector(path)
        if projector:
            # Vision encoder on the CPU: a few seconds per image, but every
            # byte of VRAM stays with the language model (smarter + longer context).
            cmd += ["--mmproj", str(projector), "--no-mmproj-offload"]
        log.lines.clear()
        log.lines.append("$ " + " ".join(cmd))
        _state.update(model=model_id, port=port, plan=plan.to_dict(), error="", loading=True)
        _proc = proc = procs.spawn(cmd, exe.parent, log)
    try:
        deadline = time.time() + wait
        while time.time() < deadline:
            if _proc is not proc:  # stopped meanwhile (the GPU went to the image engine)
                return {"ok": False, "reason": "stopped"}
            if proc.poll() is not None:
                _state["error"] = diagnose(log.tail(80))
                return {"ok": False, "reason": "exited", "detail": _state["error"], "log": log.tail(40)}
            if procs.healthy(f"http://127.0.0.1:{port}/health"):
                return {"ok": True, **state(), "running": True, "loading": False}
            time.sleep(0.4)
        _state["error"] = "timeout"
        return {"ok": False, "reason": "timeout"}
    finally:
        if _proc is proc or _proc is None:
            _state["loading"] = False


def diagnose(lines: list[str]) -> str:
    text = "\n".join(lines).lower()
    if "out of memory" in text or "failed to allocate" in text or "erroroutofdevicememory" in text:
        return "llm.oom"
    if "unknown model architecture" in text:
        return "llm.unsupported_arch"
    if "failed to load model" in text:
        return "llm.load_failed"
    return "llm.exited"


def stop() -> dict[str, Any]:
    global _proc
    with _lock:
        proc, _proc = _proc, None
        _state.update(model="", port=0, plan=None)
    procs.stop(proc)
    return {"ok": True}


# ---------------------------------------------------------------------------
# chat API (backend-agnostic)
# ---------------------------------------------------------------------------

class Unavailable(RuntimeError):
    def __init__(self, reason: str, detail: str = ""):
        super().__init__(reason)
        self.reason, self.detail = reason, detail


def is_local(cap: str = "chat") -> bool:
    from .. import cloud

    return cloud.engine(cap)["mode"] == "local"


def endpoint(cap: str = "chat") -> tuple[str, dict[str, str], str]:
    """(base_url, headers, model) for a capability - the local llama.cpp server
    (started if needed) or the cloud provider chosen for it."""
    from .. import cloud

    if is_local(cap):
        # the model that is already loaded (e.g. one the user just loaded on the Models page) keeps serving
        chosen = settings.load()["llm_model"]  # a model picked in Settings since then takes over
        if _proc and _proc.poll() is None and _state["model"] and not _state.get("loading") \
                and (not chosen or chosen == _state["model"]) \
                and procs.healthy(f"http://127.0.0.1:{_state['port']}/health"):
            return base_url(), {}, Path(_state["model"]).stem
        result = start()
        if not result.get("ok"):
            raise Unavailable(f"llm.{result.get('reason')}", str(result.get("detail", "")))
        return base_url(), {}, Path(_state["model"]).stem
    try:
        url, headers, model, _ = cloud.target(cap)
    except cloud.CloudError as exc:
        key, _, detail = str(exc).partition(":")
        raise Unavailable(key, detail) from exc
    if not model:
        listed = remote_models(url, headers)
        if not listed:
            raise Unavailable("llm.api_offline")
        model = listed[0]
    return url, headers, model


def remote_models(url: str, headers: dict[str, str] | None = None) -> list[str]:
    try:
        response = requests.get(url.rstrip("/") + "/models", headers=headers or {}, timeout=3)
        response.raise_for_status()
        return [m["id"] for m in response.json().get("data", []) if m.get("id")]
    except (requests.RequestException, ValueError, KeyError):
        return []


def _payload(messages: list[dict[str, Any]], model: str, options: dict[str, Any], stream: bool) -> dict:
    body = {"model": model, "messages": messages, "stream": stream}
    for key in ("temperature", "top_p", "max_tokens", "seed", "stop", "response_format",
                "frequency_penalty", "presence_penalty"):
        if options.get(key) is not None:
            body[key] = options[key]
    if stream:
        body["stream_options"] = {"include_usage": True}
    return body


def complete(messages: list[dict[str, Any]], cap: str = "chat", **options: Any) -> str:
    url, headers, model = endpoint(cap)
    response = requests.post(url.rstrip("/") + "/chat/completions", headers=headers,
                             json=_payload(messages, model, options, False), timeout=600)
    if response.status_code >= 400:
        raise Unavailable("llm.request_failed", response.text[:300])
    response.encoding = "utf-8"
    data = response.json()
    return _strip_think(data["choices"][0]["message"].get("content") or "")


def stream(messages: list[dict[str, Any]], cap: str = "chat", **options: Any) -> Iterator[dict[str, Any]]:
    """Yield {"delta": str} chunks then {"done": True, "usage": ..., "tps": ...}."""
    url, headers, model = endpoint(cap)
    started = time.time()
    first = None
    tokens = 0
    usage: dict[str, Any] = {}
    with requests.post(url.rstrip("/") + "/chat/completions", headers=headers, stream=True,
                       json=_payload(messages, model, options, True), timeout=(10, 600)) as response:
        if response.status_code >= 400:
            raise Unavailable("llm.request_failed", response.text[:300])
        # SSE has no charset in its content type, and requests would fall back
        # to ISO-8859-1 for text/* - which turns "Karaköy" into "KarakÃ¶y".
        response.encoding = "utf-8"
        for raw in response.iter_lines(decode_unicode=True):
            if not raw or not raw.startswith("data:"):
                continue
            data = raw[5:].strip()
            if data == "[DONE]":
                break
            try:
                chunk = json.loads(data)
            except ValueError:
                continue
            if chunk.get("usage"):
                usage = chunk["usage"]
            for choice in chunk.get("choices") or []:
                delta = (choice.get("delta") or {}).get("content")
                if delta:
                    first = first or time.time()
                    tokens += 1
                    yield {"delta": delta}
    elapsed = time.time() - (first or started)
    completion = usage.get("completion_tokens") or tokens
    tps = round(completion / elapsed, 1) if elapsed > 0 else 0
    _record_speed(tps, usage)
    yield {"done": True, "usage": usage, "tps": tps, "model": model,
           "ttft": round((first or time.time()) - started, 2)}


def _record_speed(tps: float, usage: dict[str, Any]) -> None:
    if not is_local("chat") or not _state["model"] or tps <= 0:
        return
    profile = host_profile()
    entry = profile["models"].setdefault(_state["model"], {})
    entry.update(tps=tps, plan=_state["plan"], updated=time.time())
    _save_host(profile)


def _strip_think(text: str) -> str:
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL | re.IGNORECASE)
    return re.sub(r"^.*?</think>", "", text, flags=re.DOTALL | re.IGNORECASE).strip()


def tokenize_count(text: str) -> int:
    """Token count via the local server when running, else a fast estimate."""
    if _proc and _proc.poll() is None and _state["port"]:
        try:
            response = requests.post(f"http://127.0.0.1:{_state['port']}/tokenize",
                                     json={"content": text}, timeout=10)
            return len(response.json().get("tokens", []))
        except (requests.RequestException, ValueError):
            pass
    return max(1, len(text) // 4)


downloads.register_handler("llama-runtime", _on_runtime)


def chat_tools(messages: list[dict[str, Any]], tools: list[dict[str, Any]], cap: str = "chat",
               **options: Any) -> dict[str, Any]:
    """One non-streaming turn with OpenAI-style tool calling. Returns the
    assistant message (``content`` and/or ``tool_calls``)."""
    url, headers, model = endpoint(cap)
    body = _payload(messages, model, options, False)
    body["tools"] = tools
    body["tool_choice"] = options.get("tool_choice") or "auto"
    response = requests.post(url.rstrip("/") + "/chat/completions", headers=headers, json=body, timeout=900)
    if response.status_code >= 400:
        raise Unavailable("llm.request_failed", response.text[:300])
    response.encoding = "utf-8"
    message = response.json()["choices"][0]["message"]
    if message.get("content"):
        message["content"] = _strip_think(message["content"])
    return message
