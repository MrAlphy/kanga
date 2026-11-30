"""Image generation through stable-diffusion.cpp's ``sd-server``.

The server keeps weights resident between generations and understands
"recipes" (Flux, Z-Image, Qwen-Image, SDXL, SD1.5, ...). Kanga points it at
``models/image`` and drives its native async job API.
"""

from __future__ import annotations

import base64
import threading
import time
from pathlib import Path
from typing import Any

import requests

from .. import downloads, paths
from . import procs

REPO = "leejet/stable-diffusion.cpp"
_lock = threading.RLock()
_proc = None
_port = 0
log = procs.LogBuffer()


def binary() -> Path | None:
    return procs.find_binary(paths.SD_DIR, "sd-server")


def install() -> dict[str, Any]:
    if binary():
        return {"ok": True, "installed": True}
    system, arch = procs.platform_tags()
    patterns = {
        "win": [rf"bin-win-vulkan-{arch}\.zip$", rf"bin-win-cpu-{arch}\.zip$"],
        "macos": [r"bin-Darwin-macOS-[\d.]+-arm64\.zip$"],  # universal (arm64 + x86_64) build
        "ubuntu": [r"bin-Linux-Ubuntu-.*-x86_64-vulkan\.zip$", r"bin-Linux-Ubuntu-.*-x86_64\.zip$"],
    }[system]
    try:
        return {**procs.start_install(REPO, patterns, "sd-runtime", "stable-diffusion.cpp"),
                "installed": False}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": "network.failed", "detail": str(exc)[:200]}


def _on_runtime(job: dict[str, Any]) -> None:
    stop()
    procs.install_zip(job, paths.SD_DIR)


def url(path: str = "") -> str:
    return f"http://127.0.0.1:{_port}{path}"


def running() -> bool:
    return bool(_proc and _proc.poll() is None and procs.healthy(url("/sdcpp/v1/models/status"), 1.5))


def start(wait: float = 60) -> dict[str, Any]:
    global _proc, _port
    exe = binary()
    if exe is None:
        install()
        return {"ok": False, "reason": "runtime_missing"}
    with _lock:
        if running():
            return {"ok": True}
        loading = _proc is not None and _proc.poll() is None
    if loading:  # another request is starting it: wait for that start instead of killing it
        proc = _proc
        deadline = time.time() + wait
        while time.time() < deadline and proc is _proc and proc.poll() is None:
            if procs.healthy(url("/sdcpp/v1/models/status"), 1.0):
                return {"ok": True}
            time.sleep(0.3)
    with _lock:
        if running():
            return {"ok": True}
        stop()
        _port = procs.free_port(8282)
        cmd = [str(exe), "--listen-ip", "127.0.0.1", "--listen-port", str(_port),
               "--model-dir", str(paths.IMAGE_DIR), "--weight-residency-ttl", "900",
               "--no-media-view"]
        log.lines.clear()
        log.lines.append("$ " + " ".join(cmd))
        _proc = proc = procs.spawn(cmd, exe.parent, log)
    deadline = time.time() + wait
    while time.time() < deadline:
        if _proc is not proc:  # stopped meanwhile (the GPU went to the chat model)
            return {"ok": False, "reason": "stopped"}
        if proc.poll() is not None:
            return {"ok": False, "reason": "exited", "log": log.tail(30)}
        if procs.healthy(url("/sdcpp/v1/models/status"), 1.0):
            return {"ok": True}
        time.sleep(0.3)
    return {"ok": False, "reason": "timeout"}


def stop() -> dict[str, Any]:
    global _proc
    with _lock:
        proc, _proc = _proc, None
    procs.stop(proc)
    return {"ok": True}


def _get(path: str) -> Any:
    response = requests.get(url(path), timeout=20)
    response.raise_for_status()
    return response.json()


def catalog() -> dict[str, Any]:
    """Recipes known to the server + model files found on the drive."""
    started = start()
    if not started.get("ok"):
        return {"ok": False, "reason": started.get("reason"), "recipes": [], "files": []}
    requests.post(url("/sdcpp/v1/models/refresh"), timeout=30)
    recipes = _get("/sdcpp/v1/recipes").get("recipes", [])
    files = _get("/sdcpp/v1/model-files").get("files", [])
    status = _get("/sdcpp/v1/models/status")
    return {"ok": True, "recipes": recipes, "files": files, "status": status}


def submit(request: dict[str, Any]) -> dict[str, Any]:
    started = start()
    if not started.get("ok"):
        return {"ok": False, "reason": started.get("reason")}
    response = requests.post(url("/sdcpp/v1/img_gen"), json=request, timeout=60)
    data = response.json() if response.headers.get("content-type", "").startswith("application/json") else {}
    if response.status_code >= 400:
        return {"ok": False, "reason": data.get("code") or f"http_{response.status_code}",
                "detail": data.get("error") or response.text[:300]}
    return {"ok": True, "job": data}


def job(job_id: str) -> dict[str, Any]:
    try:
        response = requests.get(url(f"/sdcpp/v1/jobs/{job_id}"), timeout=20)
    except requests.RequestException:  # engine stopped (e.g. unloaded for the text model)
        return {"status": "missing"}
    if response.status_code >= 400:
        return {"status": "missing"}
    return response.json()


def cancel(job_id: str) -> dict[str, Any]:
    requests.post(url(f"/sdcpp/v1/jobs/{job_id}/cancel"), timeout=20)
    return {"ok": True}


def decode_images(result: dict[str, Any]) -> list[bytes]:
    return [base64.b64decode(img["b64_json"]) for img in (result or {}).get("images", [])
            if img.get("b64_json")]


downloads.register_handler("sd-runtime", _on_runtime)
