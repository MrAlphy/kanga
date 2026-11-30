"""Native window via pywebview (Edge WebView2 on Windows). WebView2 is part
of Windows 10/11, so nothing is installed on the host; its profile is kept on
the drive. Falls back to the default browser."""

from __future__ import annotations

import threading
import webbrowser

from . import APP_NAME, paths


def run_window(url: str) -> None:
    try:
        import webview
    except ImportError:
        _fallback(url)
        return
    window = webview.create_window(APP_NAME, url, width=1440, height=920, min_size=(1000, 660),
                                   background_color="#0A0B10", text_select=True)

    def on_closed() -> None:
        from . import browser, vault
        from .engines import image, llm

        browser.close()
        llm.stop()
        image.stop()
        vault.lock()

    window.events.closed += on_closed
    icon = paths.APP_DIR / "assets" / "icon.ico"
    try:
        webview.start(icon=str(icon) if icon.is_file() else None, private_mode=False,
                      storage_path=str(paths.WEBVIEW_DIR))
    except Exception:  # noqa: BLE001
        _fallback(url)


def _fallback(url: str) -> None:
    webbrowser.open(url)
    print(f"{APP_NAME} is running at {url} - press Ctrl+C to quit.")
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        pass
