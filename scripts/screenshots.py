"""Capture README screenshots from a running Kanga (headless Edge/Chrome via CDP).

    python scripts/screenshots.py --url http://127.0.0.1:8300

Writes docs/screenshots/*.png at 1440x900 @2x. A demo draft is injected into
localStorage so the Create page shows a realistic script.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import json
import os
import shutil
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

import websockets

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "screenshots"
BROWSERS = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    "google-chrome", "chromium", "msedge",
]
DRAFT = {
    "subject": "5 mind-blowing facts about the ocean",
    "language": "en",
    "preset": "shorts",
    "paragraphs": 2,
    "script": (
        "The ocean covers more than seventy percent of our planet, yet over eighty percent of it "
        "has never been mapped or explored. The Mariana Trench is so deep that Mount Everest would "
        "sink without a trace, with more than two kilometres of water still above its peak.\n\n"
        "Half of the oxygen you breathe was produced by tiny ocean plankton. And somewhere below "
        "the surface, a blue whale's heart, as big as a small car, is beating right now."
    ),
    "terms": ["ocean waves", "deep sea", "mariana trench", "plankton", "blue whale"],
    "voice": "en-US-AndrewMultilingualNeural-Male",
}
WRITE = ("# Why local AI matters\n\nRunning models on your own hardware means your words never leave your desk. "
         "It also means you can work on a plane, in a basement lab, or anywhere the Wi-Fi gives up.\n\n"
         "Kanga goes one step further: the whole studio lives on a USB stick, so your assistant, your models "
         "and your encrypted notes travel with you from computer to computer.")
IMAGE = {"pack": "z-image-turbo", "prompt": "futuristic kangaroo astronaut on the moon, studio lighting", "style": "3d", "ratio": "1:1"}
SHOTS = [("chat", "#/chat/c20261126-231720-02c564"), ("image", "#/image"), ("gallery", "#/gallery"), ("models", "#/models"),
         ("write", "#/write"), ("voice", "#/voice"), ("drive", "#/drive"), ("settings", "#/settings")]


def browser() -> str:
    for candidate in BROWSERS:
        found = candidate if os.path.isfile(candidate) else shutil.which(candidate)
        if found:
            return found
    raise SystemExit("no Chromium-based browser found")


async def capture(url: str, port: int) -> None:
    info = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list").read())
    page = next(t for t in info if t["type"] == "page")
    async with websockets.connect(page["webSocketDebuggerUrl"], max_size=64 * 1024 * 1024) as ws:
        seq = 0

        async def call(method: str, **params):
            nonlocal seq
            seq += 1
            await ws.send(json.dumps({"id": seq, "method": method, "params": params}))
            while True:
                message = json.loads(await ws.recv())
                if message.get("id") == seq:
                    return message.get("result", {})

        await call("Emulation.setDeviceMetricsOverride", width=1440, height=900, deviceScaleFactor=2,
                   mobile=False)
        await call("Emulation.setEmulatedMedia", features=[{"name": "prefers-color-scheme", "value": "dark"}])
        await call("Page.navigate", url=url)
        await asyncio.sleep(2)
        await call("Runtime.evaluate", expression=f"localStorage.setItem('kanga.write.v1', {json.dumps(WRITE)})")
        await call("Runtime.evaluate", expression=f"localStorage.setItem('kanga.image.v1', {json.dumps(json.dumps(IMAGE))})")
        OUT.mkdir(parents=True, exist_ok=True)
        for name, route in SHOTS:
            await call("Page.navigate", url=f"{url}/{route}")
            await call("Page.reload")
            await asyncio.sleep(4)
            shot = await call("Page.captureScreenshot", format="png")
            (OUT / f"{name}.png").write_bytes(base64.b64decode(shot["data"]))
            print("saved", name)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8300")
    args = parser.parse_args()
    port = 9333
    profile = tempfile.mkdtemp(prefix="reelsmith-shots-")
    proc = subprocess.Popen([browser(), "--headless=new", f"--remote-debugging-port={port}",
                             f"--user-data-dir={profile}", "--hide-scrollbars", "--mute-audio",
                             "about:blank"])
    try:
        time.sleep(2.5)
        asyncio.run(capture(args.url.rstrip("/"), port))
    finally:
        proc.terminate()
        shutil.rmtree(profile, ignore_errors=True)


if __name__ == "__main__":
    main()
