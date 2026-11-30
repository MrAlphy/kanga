"""Render the app icon (PNG + multi-size ICO) and the GitHub social preview.

    python scripts/make_assets.py

Needs Pillow and a bold TTF (defaults to the engine's Be Vietnam Pro Bold).
"""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
FONT_CANDIDATES = [
    Path.home() / "AppData/Local/Reelsmith-dev/engine/resource/fonts/BeVietnamPro-Bold.ttf",
    Path.home() / "AppData/Local/Kanga-dev/engine/resource/fonts/BeVietnamPro-Bold.ttf",
    Path("C:/Windows/Fonts/segoeuib.ttf"),
]
ORANGE, PINK = (139, 124, 255), (34, 211, 238)


def font(size: int) -> ImageFont.FreeTypeFont:
    for candidate in FONT_CANDIDATES:
        if candidate.is_file():
            return ImageFont.truetype(str(candidate), size)
    sys.exit("no bold font found - pass one via FONT_CANDIDATES")


def gradient(size: tuple[int, int]) -> Image.Image:
    w, h = size
    img = Image.new("RGB", size)
    px = img.load()
    for y in range(h):
        for x in range(w):
            t = (x / w + y / h) / 2
            px[x, y] = tuple(int(a + (b - a) * t) for a, b in zip(ORANGE, PINK, strict=True))
    return img


def icon(size: int = 1024) -> Image.Image:
    scale = 4
    big = size * scale
    mask = Image.new("L", (big, big), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, big - 1, big - 1), radius=int(big * 0.235), fill=255)
    base = gradient((256, 256)).resize((big, big), Image.BICUBIC).convert("RGBA")
    base.putalpha(mask)
    draw = ImageDraw.Draw(base)
    # play-triangle notch + "K" monogram
    f = font(int(big * 0.62))
    box = draw.textbbox((0, 0), "K", font=f)
    x = (big - (box[2] - box[0])) / 2 - box[0] + big * 0.01
    y = (big - (box[3] - box[1])) / 2 - box[1]
    draw.text((x, y), "K", font=f, fill="white")
    return base.resize((size, size), Image.LANCZOS)


def social(mark: Image.Image) -> Image.Image:
    w, h = 1280, 640
    img = Image.new("RGB", (w, h), (11, 13, 18))
    glow = Image.new("RGB", (w, h), (11, 13, 18))
    ImageDraw.Draw(glow).ellipse((760, -200, 1500, 540), fill=(40, 50, 120))
    img = Image.blend(img, glow.filter(ImageFilter.GaussianBlur(160)), 0.9)
    img.paste(mark.resize((168, 168), Image.LANCZOS), (96, 120), mark.resize((168, 168), Image.LANCZOS))
    draw = ImageDraw.Draw(img)
    draw.text((96, 318), "Kanga", font=font(96), fill=(238, 241, 246))
    draw.text((100, 438), "Chat · Write · Paint · Speak · Translate.", font=font(38), fill=(169, 178, 195))
    draw.text((100, 498), "Runs from a USB stick · no install · 100% private", font=font(30), fill=(139, 124, 255))
    return img


def main() -> None:
    ASSETS.mkdir(exist_ok=True)
    mark = icon()
    mark.save(ASSETS / "icon.png")
    mark.save(ASSETS / "icon.ico", sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])
    social(mark).save(ASSETS / "social-preview.png", optimize=True)
    print("wrote", *(p.name for p in ASSETS.iterdir()))


if __name__ == "__main__":
    main()
