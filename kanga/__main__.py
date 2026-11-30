"""Entry point.

    python -m kanga            desktop window (browser fallback)
    python -m kanga serve      headless, http://127.0.0.1:8300
    python -m kanga doctor     diagnostics
"""

from __future__ import annotations

import argparse
import json
import socket
import sys
import threading
import time
import urllib.request
import webbrowser

from . import APP_NAME, __version__, paths

PORT = 8300


def _is_kanga(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=1) as r:
            return json.loads(r.read()).get("app") == APP_NAME
    except Exception:  # noqa: BLE001
        return False


def _free(preferred: int) -> int:
    for port in range(preferred, preferred + 50):
        with socket.socket() as probe:
            probe.settimeout(0.2)
            if probe.connect_ex(("127.0.0.1", port)) != 0:
                return port
    raise SystemExit("no free port")


def _wait(port: int, timeout: float = 60) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if _is_kanga(port):
            return True
        time.sleep(0.15)
    return False


def _setup_logging() -> None:
    paths.LOGS_DIR.mkdir(parents=True, exist_ok=True)
    log_file = paths.LOGS_DIR / "kanga.log"
    if sys.stdout is None or sys.stderr is None:  # pythonw / windowed
        stream = open(log_file, "a", encoding="utf-8", buffering=1)  # noqa: SIM115
        sys.stdout = sys.stdout or stream
        sys.stderr = sys.stderr or stream


def _serve(port: int, block: bool) -> None:
    import uvicorn

    server = uvicorn.Server(uvicorn.Config("kanga.api:app", host="127.0.0.1", port=port,
                                           log_level="warning", access_log=False))
    if block:
        server.run()
    else:
        threading.Thread(target=server.run, name="uvicorn", daemon=True).start()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="kanga", description=f"{APP_NAME} {__version__}")
    parser.add_argument("command", nargs="?", default="desktop", choices=["desktop", "serve", "doctor"])
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args(argv)

    paths.confine_to_root()
    paths.ensure()
    _setup_logging()

    if args.command == "doctor":
        from . import hardware, optimizer, usb
        from .engines import image, llm, voice

        hw = hardware.probe()
        print(json.dumps({"version": __version__, "root": str(paths.ROOT), "drive": usb.here(),
                          "hardware": hw.to_dict(), "budget": optimizer.budget(hw),
                          "llama": llm.state(), "image": {"installed": image.binary() is not None},
                          "voice": voice.installed(), "models": [m["id"] for m in llm.local_models()]},
                         indent=2, ensure_ascii=False, default=str))
        return

    if _is_kanga(args.port):
        webbrowser.open(f"http://127.0.0.1:{args.port}")
        return
    port = _free(args.port)
    url = f"http://127.0.0.1:{port}"
    if args.command == "serve":
        print(f"{APP_NAME} {__version__} -> {url}   (data: {paths.ROOT})")
        if not args.no_browser:
            threading.Thread(target=lambda: _wait(port) and webbrowser.open(url), daemon=True).start()
        _serve(port, block=True)
        return
    _serve(port, block=False)
    if not _wait(port):
        raise SystemExit("server did not start - see data/logs/kanga.log")
    from .desktop import run_window

    run_window(url)


if __name__ == "__main__":
    main()
