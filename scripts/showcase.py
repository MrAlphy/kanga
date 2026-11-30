"""Screenshots and a screen-recorded demo of a running Kanga, for the README and the release page.

    python scripts/showcase.py --url http://127.0.0.1:8300            # screenshots -> docs/screenshots
    python scripts/showcase.py --url http://127.0.0.1:8300 --demo     # also docs/demo.mp4 + docs/demo.gif

Point it at a Kanga with English UI, a chat model and some content in the gallery (a demo drive, not your own
data - everything visible ends up in the repository). Uses Playwright's Chromium; ffmpeg (from the portable
build or PATH) turns the recording into MP4 and an optimised GIF.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SHOTS = ROOT / "docs" / "screenshots"
PAGES = ["chat", "video", "gallery", "models", "image", "voice", "translate", "write", "browser", "drive", "settings"]


def ffmpeg_exe() -> str:
    for candidate in (ROOT / ".portable" / "app" / "bin" / "ffmpeg" / "ffmpeg.exe",
                      Path(r"D:\app\bin\ffmpeg\ffmpeg.exe")):
        if candidate.is_file():
            return str(candidate)
    found = shutil.which("ffmpeg")
    if not found:
        raise SystemExit("ffmpeg not found")
    return found


def launch(pw):
    """Microsoft Edge (always on Windows), else Playwright's Chromium."""
    try:
        return pw.chromium.launch(channel="msedge")
    except Exception:  # noqa: BLE001
        return pw.chromium.launch(channel="chromium")


def settle(page: Page, seconds: float = 1.2) -> None:
    page.wait_for_load_state("networkidle")
    time.sleep(seconds)


def go(page: Page, url: str, name: str) -> None:
    page.evaluate(f"location.hash = '{name}'")
    settle(page)


def screenshots(page: Page, url: str) -> None:
    SHOTS.mkdir(parents=True, exist_ok=True)
    page.goto(url)
    settle(page, 3)
    for name in PAGES:
        go(page, url, name)
        if name == "chat":  # open the most recent conversation
            first = page.locator(".chat-item").first
            if first.count():
                first.click()
                settle(page)
        if name == "video":
            slot = page.locator(".page-slot:not([hidden])")
            option = slot.get_by_text("Documentary", exact=True)
            if option.count():
                option.first.click()
            slot.locator("input.input").first.fill("The story of Cappadocia's fairy chimneys")
            settle(page, 0.6)
        page.screenshot(path=str(SHOTS / f"{name}.png"))
        print("shot", name)
        if name == "gallery" and page.locator(".page-slot:not([hidden]) .tile").count():  # a finished documentary with its YouTube pack
            page.locator(".page-slot:not([hidden]) .tile").first.click()
            settle(page, 1.5)
            page.locator("video").first.evaluate("v => { v.pause(); v.currentTime = 20; }")
            settle(page, 1)
            page.screenshot(path=str(SHOTS / "documentary.png"))
            if page.locator(".lightbox").count():
                page.locator(".lightbox .side .btn.ghost.icon").first.click()
            print("shot documentary")


def type_slowly(page: Page, selector: str, text: str, delay: int = 45) -> None:
    page.locator(selector).first.click()
    page.keyboard.type(text, delay=delay)


def demo(url: str, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp())
    with sync_playwright() as pw:
        browser = launch(pw)
        context = browser.new_context(viewport={"width": 1280, "height": 760}, device_scale_factor=1,
                                      record_video_dir=str(tmp), record_video_size={"width": 1280, "height": 760})
        page = context.new_page()
        page.goto(url + "/#chat")
        settle(page, 2.5)
        page.get_by_role("button", name="New chat").first.click()
        settle(page, 0.8)
        type_slowly(page, "textarea", "Plan a relaxed 2-day trip to Cappadocia: a short list per day.")
        page.keyboard.press("Enter")
        page.wait_for_timeout(16000)  # the answer streams in
        go(page, url, "video")
        page.get_by_text("Documentary", exact=True).first.click()
        page.wait_for_timeout(700)
        type_slowly(page, "input.input", "The story of Cappadocia's fairy chimneys", 35)
        page.wait_for_timeout(1500)
        page.mouse.wheel(0, 500)
        page.wait_for_timeout(1500)
        go(page, url, "gallery")
        page.wait_for_timeout(1200)
        video_card = page.locator(".gallery-item, .tile").first
        if video_card.count():
            video_card.click()
            page.wait_for_timeout(600)
            player = page.locator("video").first
            if player.count():
                player.evaluate("v => { v.muted = true; v.play(); }")
            page.wait_for_timeout(7000)
            page.keyboard.press("Escape")
        go(page, url, "models")
        page.wait_for_timeout(2500)
        go(page, url, "settings")
        page.wait_for_timeout(1500)
        page.locator("select").first.select_option("tr")
        page.wait_for_timeout(2500)
        page.locator("select").first.select_option("ja")
        page.wait_for_timeout(2000)
        page.locator("select").first.select_option("en")
        page.wait_for_timeout(1500)
        go(page, url, "chat")
        page.wait_for_timeout(1500)
        recording = Path(page.video.path())
        context.close()
        browser.close()
    ff = ffmpeg_exe()
    mp4, gif = out / "demo.mp4", out / "demo.gif"
    subprocess.run([ff, "-y", "-i", str(recording), "-c:v", "libx264", "-preset", "slow", "-crf", "24",
                    "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(mp4)], check=True, capture_output=True)
    palette = tmp / "palette.png"
    scale = "setpts=PTS/1.5,fps=8,scale=800:-1:flags=lanczos"  # 1.5x speed keeps the GIF small
    subprocess.run([ff, "-y", "-i", str(mp4), "-vf", f"{scale},palettegen=stats_mode=diff", str(palette)],
                   check=True, capture_output=True)
    subprocess.run([ff, "-y", "-i", str(mp4), "-i", str(palette), "-lavfi",
                    f"{scale}[x];[x][1:v]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle", str(gif)],
                   check=True, capture_output=True)
    shutil.rmtree(tmp, ignore_errors=True)
    print("demo", mp4, mp4.stat().st_size // 1024, "KB;", gif, gif.stat().st_size // 1024, "KB")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8300")
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--no-shots", action="store_true")
    args = parser.parse_args()
    if not args.no_shots:
        with sync_playwright() as pw:
            browser = launch(pw)
            page = browser.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=1.5)
            screenshots(page, args.url)
            browser.close()
    if args.demo:
        demo(args.url, ROOT / "docs")


if __name__ == "__main__":
    main()
