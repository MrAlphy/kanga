"""Record Kanga's promo film: a scripted tour of a running Kanga with captions,
a visible cursor, title cards and a music bed - plus a README GIF.

    python scripts/promo.py --url http://127.0.0.1:8300

Needs a demo drive (English UI, a chat model, a finished documentary in the gallery,
nothing private - everything on screen ends up in a public video). Writes
docs/promo.mp4 (1920x1080) and docs/demo.gif. Uses Microsoft Edge through
Playwright, and ffmpeg from the portable build / PATH.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from showcase import ffmpeg_exe, launch  # noqa: E402

W, H = 1920, 1080
# The app is filmed at 1440x810 (laptop-sized, easy to read) and scaled to 1080p.
VW, VH = 1440, 810

# Captions and the cursor live in the page during recording only.
OVERLAY = """
(() => {
  const css = `
  #kp-cursor { position: fixed; left: 0; top: 0; width: 22px; height: 22px; margin: -11px 0 0 -11px; z-index: 2147483647;
    border-radius: 50%; background: rgba(139,124,255,.28); border: 2px solid rgba(139,124,255,.95);
    box-shadow: 0 0 0 6px rgba(139,124,255,.12); pointer-events: none; transition: transform .12s ease; }
  #kp-cursor.down { transform: scale(.7); background: rgba(34,211,238,.45); }
  #kp-cap { direction: ltr; position: fixed; left: 50%; top: 64px; transform: translate(-50%, -16px); opacity: 0; z-index: 2147483646;
    padding: 16px 30px 18px; border-radius: 18px; background: rgba(12,14,22,.82); backdrop-filter: blur(10px);
    color: #fff; font: 600 30px/1.25 Inter, "Segoe UI", system-ui, sans-serif; text-align: center; pointer-events: none;
    box-shadow: 0 18px 60px rgba(0,0,0,.35); transition: opacity .35s ease, transform .35s ease; max-width: 78vw; }
  #kp-cap small { display: block; margin-top: 6px; font: 500 19px/1.3 Inter, "Segoe UI", system-ui, sans-serif; color: #b8c0d6; }
  #kp-cap.on { opacity: 1; transform: translate(-50%, 0); }
  #kp-cap .bar { display: block; height: 4px; width: 64px; margin: 0 auto 10px; border-radius: 4px;
    background: linear-gradient(90deg, #8b7cff, #22d3ee); }`;
  const add = () => {
    if (document.getElementById("kp-cursor")) return;
    const style = document.createElement("style"); style.textContent = css; document.head.appendChild(style);
    const cursor = document.createElement("div"); cursor.id = "kp-cursor"; document.body.appendChild(cursor);
    const cap = document.createElement("div"); cap.id = "kp-cap"; document.body.appendChild(cap);
    addEventListener("mousemove", (e) => { cursor.style.left = e.clientX + "px"; cursor.style.top = e.clientY + "px"; }, true);
    addEventListener("mousedown", () => cursor.classList.add("down"), true);
    addEventListener("mouseup", () => cursor.classList.remove("down"), true);
    window.__cap = (title, sub) => {
      if (!title) { cap.classList.remove("on"); return; }
      cap.innerHTML = '<span class="bar"></span>' + title + (sub ? "<small>" + sub + "</small>" : "");
      cap.classList.add("on");
    };
  };
  if (document.readyState === "loading") addEventListener("DOMContentLoaded", add); else add();
})();
"""


class Tour:
    def __init__(self, page: Page, url: str) -> None:
        self.page, self.url = page, url
        self.mouse = (VW / 2, VH / 2)

    def wait(self, seconds: float) -> None:
        self.page.wait_for_timeout(int(seconds * 1000))

    def caption(self, title: str = "", sub: str = "") -> None:
        self.page.evaluate("([t, s]) => window.__cap && window.__cap(t, s)", [title, sub])

    def move(self, x: float, y: float, steps: int = 28) -> None:
        self.page.mouse.move(x, y, steps=steps)
        self.mouse = (x, y)

    def click(self, locator, settle: float = 0.5) -> None:
        target = locator.first
        target.scroll_into_view_if_needed()
        box = target.bounding_box()
        if box:
            self.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
            self.wait(0.15)
            self.page.mouse.down()
            self.wait(0.08)
            self.page.mouse.up()
        else:
            target.click()
        self.wait(settle)

    def type(self, locator, text: str, delay: int = 42) -> None:
        self.click(locator, 0.2)
        self.page.keyboard.type(text, delay=delay)

    def until_answered(self, limit: float = 40) -> None:
        """Wait until the answer has finished streaming."""
        self.wait(1.5)
        try:
            self.page.wait_for_function(
                "() => !document.querySelector('.page-slot:not([hidden]) .thinking') && "
                "![...document.querySelectorAll('.page-slot:not([hidden]) button')].some(b => b.textContent.trim() === 'Stop')", timeout=limit * 1000)
        except Exception:  # noqa: BLE001 - keep filming
            pass

    def rail(self, label: str) -> None:
        self.click(self.page.locator(".rail-btn", has_text=label), 1.2)

    def visible(self, selector: str):
        return self.page.locator(f".page-slot:not([hidden]) {selector}")


def record(url: str, out: Path) -> Path:
    with sync_playwright() as pw:
        browser = launch(pw)
        context = browser.new_context(viewport={"width": VW, "height": VH}, device_scale_factor=1,
                                      record_video_dir=str(out), record_video_size={"width": VW, "height": VH})
        context.add_init_script(OVERLAY)
        page = context.new_page()
        page.goto(url + "/#chat")
        page.wait_for_load_state("networkidle")
        tour = Tour(page, url)
        tour.wait(1.5)

        # 1 - chat, answered by a model running on this PC
        tour.caption("A private AI that runs on your PC", "No account, no cloud, nothing leaves the drive")
        tour.click(page.get_by_role("button", name="New chat"), 0.8)
        tour.type(tour.visible("textarea"), "Give me three fun facts about Cappadocia, one line each.")
        page.keyboard.press("Enter")
        tour.wait(2)
        tour.caption("Answers stream in, here, offline", "Gemma 4 E4B on an 8 GB laptop GPU")
        tour.until_answered()
        tour.wait(2.5)

        # 2 - the agent uses tools on its own
        tour.caption("The agent picks its own tools", "Web research, a real browser, this PC, weather, images, videos")
        tour.click(page.get_by_role("button", name="New chat"), 0.8)
        tour.click(tour.visible("button", ).filter(has_text="Agent"), 0.4)
        tour.type(tour.visible("textarea"), "Which graphics card does this PC have, and how much memory?")
        page.keyboard.press("Enter")
        tour.until_answered(limit=14)  # a slow weather service must not stall the film
        tour.wait(2.5)

        # 3 - Ctrl+K and the documentary studio
        tour.caption("Press Ctrl+K to go anywhere", "")
        tour.wait(0.8)
        page.keyboard.press("Control+k")
        tour.wait(0.6)
        page.keyboard.type("docu", delay=120)
        tour.wait(0.8)
        page.keyboard.press("Enter")
        tour.wait(1.6)
        tour.caption("Type a topic. Get a documentary.", "Chapters, narration, licensed photos, music and subtitles")
        tour.type(tour.visible("input.input"), "The story of Cappadocia's fairy chimneys", 38)
        tour.wait(1.2)
        tour.move(VW * 0.55, VH * 0.45)
        page.mouse.wheel(0, 380)
        tour.wait(2.2)
        page.mouse.wheel(0, -380)
        tour.wait(1)

        # 4 - the finished film and its YouTube pack
        tour.caption("…and a ready-to-upload YouTube pack", "Title, description with chapters, credits, subtitles, thumbnail")
        tour.rail("Gallery")
        tile = tour.visible(".tile")
        if tile.count():
            tour.click(tile, 1.2)
            page.locator(".lightbox video").first.evaluate("v => { v.muted = true; v.currentTime = 6; v.play(); }")
            tour.wait(7)
            page.keyboard.press("Escape")
            close = page.locator(".lightbox .side .btn.ghost.icon")
            if close.count():
                tour.click(close, 0.6)

        # 5 - tuned for this PC
        tour.caption("Tuned for every PC it's plugged into", "Picks the models that fit, measures free graphics memory")
        tour.rail("Models")
        tour.wait(3.5)

        # 6 - 34 languages
        tour.caption("34 languages", "Right-to-left included")
        tour.rail("Settings")
        select = tour.visible("select").first
        for code in ("tr", "ja", "ar", "en"):
            select.select_option(code)
            tour.wait(1.6)
        tour.caption("")
        tour.rail("Chat")
        tour.wait(1.2)
        video = Path(page.video.path())
        context.close()
        browser.close()
    return video


def card(ff: str, work: Path, name: str, title: str, sub: str, seconds: float, font: Path) -> Path:
    """A title card: dark gradient, the logo, a title and a line under it."""
    logo = ROOT / "assets" / "icon.png"
    (work / f"{name}-t.txt").write_bytes(title.encode("utf-8"))
    (work / f"{name}-s.txt").write_bytes(sub.encode("utf-8"))
    shutil.copy(font, work / "card.ttf")
    out = work / f"{name}.mp4"
    graph = (
        f"color=c=0x0b0d12:s={W}x{H}:d={seconds},format=rgba[bg];"
        f"color=c=0x283080:s={W}x{H}:d={seconds},format=rgba,geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':"
        f"a='255*max(0,1-hypot(X-{W * 0.78},Y-{H * 0.1})/{W * 0.6})'[glow];"
        "[bg][glow]overlay[base];"
        "[1:v]scale=180:180[logo];"
        f"[base][logo]overlay=x=(W-w)/2:y=H*0.24[withlogo];"
        f"[withlogo]drawtext=fontfile=card.ttf:textfile={name}-t.txt:fontcolor=white:fontsize=96:"
        f"x=(w-tw)/2:y=h*0.50,"
        f"drawtext=fontfile=card.ttf:textfile={name}-s.txt:fontcolor=0xb8c0d6:fontsize=40:x=(w-tw)/2:y=h*0.63,"
        f"fade=t=in:st=0:d=0.5,fade=t=out:st={seconds - 0.5}:d=0.5,format=yuv420p[v]"
    )
    subprocess.run([ff, "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"color=c=black:s=16x16:d={seconds}",
                    "-loop", "1", "-i", str(logo), "-filter_complex", graph, "-map", "[v]", "-t", str(seconds),
                    "-r", "30", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", out.name],
                   cwd=work, check=True)
    return out


def compose(recording: Path, out_dir: Path, work: Path) -> None:
    ff = ffmpeg_exe()
    font = next((p for p in (Path(r"C:\Windows\Fonts\segoeuib.ttf"), ROOT / "assets" / "fonts" / "Poppins-Bold.ttf")
                 if p.is_file()))
    intro = card(ff, work, "intro", "Kanga", "Your private AI studio, on a USB stick", 3.2, font)
    outro = card(ff, work, "outro", "Free. Open source. Offline.", "github.com/mrtoksik78/kanga", 3.6, font)
    tour = work / "tour.mp4"
    subprocess.run([ff, "-y", "-loglevel", "error", "-i", str(recording), "-vf",
                    f"scale={W}:{H}:flags=lanczos,unsharp=5:5:0.6,fps=30,format=yuv420p,fade=t=in:st=0:d=0.4", "-c:v", "libx264", "-crf", "18",
                    tour.name], cwd=work, check=True)
    (work / "list.txt").write_text("".join(f"file '{p.name}'\n" for p in (intro, tour, outro)), "utf-8")
    silent = work / "silent.mp4"
    subprocess.run([ff, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", "list.txt", "-c", "copy",
                    silent.name], cwd=work, check=True)
    # music: the same generated ambient bed the video studio uses (nothing to license)
    sys.path.insert(0, str(ROOT))
    from kanga import documentary

    def run(args, cwd, job_id=""):
        subprocess.run([ff, "-y", "-loglevel", "error", *args], cwd=cwd, check=True)

    music = documentary.ambient_music(work, run)
    total = float(subprocess.run([ff, "-i", silent.name], cwd=work, capture_output=True, text=True)
                  .stderr.split("Duration: ")[1].split(",")[0].split(":")[-1]) + 60 * int(
        subprocess.run([ff, "-i", silent.name], cwd=work, capture_output=True, text=True)
        .stderr.split("Duration: ")[1].split(",")[0].split(":")[1])
    promo = out_dir / "promo.mp4"
    subprocess.run([ff, "-y", "-loglevel", "error", "-i", silent.name, "-stream_loop", "-1", "-i", music.name,
                    "-filter_complex", f"[1:a]volume=0.55,afade=t=in:d=1.5,afade=t=out:st={total - 2.5:.2f}:d=2.5[a]",
                    "-map", "0:v", "-map", "[a]", "-t", f"{total:.2f}", "-c:v", "libx264", "-preset", "slow",
                    "-crf", "22", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart",
                    str(promo)], cwd=work, check=True)
    # README GIF: the tour only, a bit faster and smaller
    gif = out_dir / "demo.gif"
    scale = "setpts=PTS/1.7,fps=8,scale=800:-1:flags=lanczos"
    subprocess.run([ff, "-y", "-loglevel", "error", "-i", tour.name, "-vf", f"{scale},palettegen=stats_mode=diff",
                    "pal.png"], cwd=work, check=True)
    subprocess.run([ff, "-y", "-loglevel", "error", "-i", tour.name, "-i", "pal.png", "-lavfi",
                    f"{scale}[x];[x][1:v]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle", str(gif)],
                   cwd=work, check=True)
    print("promo", promo, promo.stat().st_size // 1024, "KB,", round(total, 1), "s;", "gif", gif.stat().st_size // 1024, "KB")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8300")
    args = parser.parse_args()
    work = Path(tempfile.mkdtemp())
    started = time.time()
    recording = record(args.url, work)
    print("recorded", recording, round(time.time() - started), "s")
    compose(recording, ROOT / "docs", work)
    shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
