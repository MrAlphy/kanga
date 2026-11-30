"""A real, visible browser on the drive that you and the AI share.

Chromium (Playwright build) runs from ``app/bin/browser`` with its profile in
``data/browser`` - bookmarks, logins and history stay on the drive. You use the
window like any browser; the agent opens its own tab in the same window and can
read, click and type there while you watch.

Playwright's sync API must stay on one thread, so every operation is posted to
a dedicated worker thread.
"""

from __future__ import annotations

import os
import queue
import re
import threading
from collections.abc import Callable
from concurrent.futures import Future
from typing import Any

from . import paths

BROWSERS_DIR = paths.BIN_DIR / "browser"
PROFILE_DIR = paths.DATA_DIR / "browser"
TEXT_LIMIT = 9000

_jobs: queue.Queue[tuple[Callable[[], Any], Future]] = queue.Queue()
_worker: threading.Thread | None = None
_state: dict[str, Any] = {"pw": None, "ctx": None, "agent_page": None}


def available() -> bool:
    patterns = ("chromium-*/chrome-win*/chrome.exe", "chromium-*/chrome-linux*/chrome",
                "chromium-*/chrome-mac*/*.app/Contents/MacOS/*")
    return any(any(BROWSERS_DIR.glob(p)) for p in patterns)


def _loop() -> None:
    while True:
        fn, future = _jobs.get()
        if future.set_running_or_notify_cancel():
            try:
                future.set_result(fn())
            except Exception as exc:  # noqa: BLE001
                future.set_exception(exc)


def _run(fn: Callable[[], Any], timeout: float = 90) -> Any:
    global _worker
    if _worker is None or not _worker.is_alive():
        _worker = threading.Thread(target=_loop, name="browser", daemon=True)
        _worker.start()
    future: Future = Future()
    _jobs.put((fn, future))
    return future.result(timeout=timeout)


# ---------------------------------------------------------------------------
# lifecycle (worker thread only)
# ---------------------------------------------------------------------------

def _ctx():
    ctx = _state["ctx"]
    if ctx is not None:
        try:
            _ = ctx.pages  # raises when the window was closed by the user
            if ctx.browser is None or ctx.browser.is_connected():
                return ctx
        except Exception:  # noqa: BLE001
            pass
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(BROWSERS_DIR)
    from playwright.sync_api import sync_playwright

    if _state["pw"] is None:
        _state["pw"] = sync_playwright().start()
    PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    ctx = _state["pw"].chromium.launch_persistent_context(
        str(PROFILE_DIR), headless=False, no_viewport=True, accept_downloads=True,
        downloads_path=str(paths.DATA_DIR / "downloads-browser"),
        args=["--start-maximized", "--no-default-browser-check", "--disable-features=Translate"],
    )
    ctx.on("close", lambda *_: _state.update(ctx=None, agent_page=None))
    _state["ctx"] = ctx
    return ctx


def _agent_page():
    ctx = _ctx()
    page = _state["agent_page"]
    if page is None or page.is_closed():
        pages = [p for p in ctx.pages if p.url in ("about:blank", "chrome://newtab/")]
        page = pages[0] if pages else ctx.new_page()
        _state["agent_page"] = page
    return page


def _clean_text(text: str) -> str:
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text)
    return text.strip()


def _snapshot(page, limit: int = TEXT_LIMIT) -> dict[str, Any]:
    try:
        page.wait_for_load_state("domcontentloaded", timeout=15000)
    except Exception:  # noqa: BLE001
        pass
    try:  # let script-rendered content (weather widgets, SPAs) arrive, but never wait long
        page.wait_for_load_state("networkidle", timeout=6000)
    except Exception:  # noqa: BLE001
        pass
    try:
        text = page.inner_text("body", timeout=8000)
    except Exception:  # noqa: BLE001
        text = ""
    links = page.evaluate(
        """() => Array.from(document.querySelectorAll('a[href]')).filter(a => a.offsetParent !== null)
            .slice(0, 60).map(a => [a.innerText.trim().slice(0, 80), a.href]).filter(l => l[0])"""
    )
    return {"url": page.url, "title": page.title(), "text": _clean_text(text)[:limit],
            "links": [{"text": t, "url": u} for t, u in links[:40]]}


# ---------------------------------------------------------------------------
# public API (any thread)
# ---------------------------------------------------------------------------

def open_window() -> dict[str, Any]:
    def go() -> dict[str, Any]:
        ctx = _ctx()
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.bring_to_front()
        return {"ok": True, "tabs": len(ctx.pages)}

    return _run(go)


def goto(url: str) -> dict[str, Any]:
    if not re.match(r"^https?://", url):
        url = "https://" + url
    def go() -> dict[str, Any]:
        page = _agent_page()
        page.bring_to_front()
        page.goto(url, wait_until="domcontentloaded", timeout=45000)
        return _snapshot(page)

    return _run(go)


def read() -> dict[str, Any]:
    return _run(lambda: _snapshot(_agent_page()))


def back() -> dict[str, Any]:
    def go() -> dict[str, Any]:
        page = _agent_page()
        page.go_back(wait_until="domcontentloaded", timeout=30000)
        return _snapshot(page)

    return _run(go)


def click(target: str) -> dict[str, Any]:
    """Click a link/button by its visible text (or a CSS selector)."""
    def go() -> dict[str, Any]:
        page = _agent_page()
        candidates = [page.get_by_role("link", name=target, exact=False),
                      page.get_by_role("button", name=target, exact=False),
                      page.get_by_text(target, exact=False)]
        if re.match(r"^[#.\[a-z]", target) and " " not in target:
            candidates.insert(0, page.locator(target))
        for locator in candidates:
            try:
                if locator.count():
                    locator.first.click(timeout=8000)
                    page.wait_for_timeout(800)
                    return _snapshot(page)
            except Exception:  # noqa: BLE001
                continue
        raise LookupError(f"nothing clickable matches '{target}'")

    return _run(go)


def type_text(field: str, text: str, submit: bool = False) -> dict[str, Any]:
    """Type into a field found by label, placeholder or name. Never into passwords."""
    def go() -> dict[str, Any]:
        page = _agent_page()
        candidates = [page.get_by_label(field, exact=False), page.get_by_placeholder(field, exact=False),
                      page.locator(f"[name='{field}']"), page.get_by_role("searchbox"),
                      page.get_by_role("textbox", name=field, exact=False)]
        for locator in candidates:
            try:
                if not locator.count():
                    continue
                element = locator.first
                if (element.get_attribute("type") or "").lower() == "password":
                    raise PermissionError("Kanga never types into password fields - please do that yourself.")
                element.fill(text, timeout=8000)
                if submit:
                    element.press("Enter")
                    page.wait_for_timeout(1200)
                return _snapshot(page)
            except PermissionError:
                raise
            except Exception:  # noqa: BLE001
                continue
        raise LookupError(f"no text field matches '{field}'")

    return _run(go)


def screenshot() -> bytes:
    return _run(lambda: _agent_page().screenshot(type="jpeg", quality=70))


def tabs() -> list[dict[str, str]]:
    def go() -> list[dict[str, str]]:
        ctx = _state["ctx"]
        if ctx is None:
            return []
        return [{"title": p.title(), "url": p.url, "agent": p is _state["agent_page"]} for p in ctx.pages]

    try:
        return _run(go, timeout=10)
    except Exception:  # noqa: BLE001
        return []


def is_open() -> bool:
    return _state["ctx"] is not None


def close() -> None:
    def go() -> None:
        if _state["ctx"] is not None:
            _state["ctx"].close()
        if _state["pw"] is not None:
            _state["pw"].stop()
        _state.update(pw=None, ctx=None, agent_page=None)

    try:
        _run(go, timeout=15)
    except Exception:  # noqa: BLE001
        pass
