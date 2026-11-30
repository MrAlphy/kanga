"""Video studio: subject -> script -> voice -> footage -> subtitles -> MP4.

Feature set modelled on MoneyPrinterTurbo (MIT) - script and keyword
generation, Pexels / Pixabay / local footage, concat and transition modes,
clip length, several variants per run, voice, background music, fully styled
subtitles - re-implemented from scratch for Kanga:

* every step can run **offline** on the drive: the script from the local
  language model, speech from Piper, footage from the local image model (with
  Ken Burns motion), subtitles timed from the speech itself (no Whisper pass);
* any step can use a cloud service instead (OpenAI-compatible chat, OpenAI or
  ElevenLabs voices, an images API, Pexels / Pixabay stock video);
* the result and its editable **project** (scenes, media, settings) go to the
  gallery, so a video can be reopened, edited scene by scene and rendered again.

Rendering is plain ffmpeg (``app/bin/ffmpeg``) driven by filter graphs, with
working files in ``data/tmp`` that are removed afterwards.
"""

from __future__ import annotations

import io
import json
import math
import os
import random
import re
import shutil
import subprocess
import threading
import time
import uuid
import wave
from pathlib import Path
from typing import Any

import requests

from . import cloud, keys, paths, providers, settings, store, translate
from .engines import llm, procs


def _ffmpeg_path() -> Path:
    """The ffmpeg on the drive; on macOS / Linux an installed one (Homebrew, apt) also works."""
    bundled = paths.BIN_DIR / "ffmpeg" / ("ffmpeg.exe" if os.name == "nt" else "ffmpeg")
    if bundled.is_file():
        return bundled
    found = shutil.which("ffmpeg") if os.name != "nt" else None
    return Path(found) if found else bundled


FFMPEG = _ffmpeg_path()
FONTS_DIR = paths.APP_DIR / "assets" / "fonts"
MUSIC_DIR = paths.MODELS_DIR / "music"
CACHE_DIR = paths.DATA_DIR / "cache" / "video"
FPS = 30
UA = {"User-Agent": "Kanga video studio"}

ASPECTS = {"9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080)}
SOURCES = ("auto", "pexels", "pixabay", "wikimedia", "ai", "gallery")
STYLES = ("short", "documentary")
CONCAT = ("random", "sequential")
TRANSITIONS = {  # name shown in the UI -> ffmpeg xfade transition(s)
    "none": [], "shuffle": ["fade", "slideleft", "slideright", "slideup", "slidedown", "wipeleft", "circleopen",
                            "dissolve", "smoothleft", "zoomin"],
    "fade": ["fade"], "fadeblack": ["fadeblack"], "slide": ["slideleft"], "slideup": ["slideup"],
    "wipe": ["wipeleft"], "circle": ["circleopen"], "dissolve": ["dissolve"], "zoom": ["zoomin"],
}
POSITIONS = ("bottom", "center", "top", "custom")
FONTS = {  # family name -> file in assets/fonts
    "Poppins": "Poppins-Bold.ttf", "Poppins ExtraBold": "Poppins-ExtraBold.ttf",
    "Anton": "Anton-Regular.ttf", "Bebas Neue": "BebasNeue-Regular.ttf",
}
# Scripts our bundled fonts do not cover use a font of the operating system:
# for each script, (family, font files) candidates for Windows, macOS and Linux.
_UNICODE = [("Arial Unicode MS", ["Arial Unicode.ttf"])]  # macOS: covers most scripts
_NOTO = lambda *names: [(f"Noto Sans {n}", [f"NotoSans{n.replace(' ', '')}-Bold.ttf",  # noqa: E731
                                            f"NotoSans{n.replace(' ', '')}-Regular.ttf"]) for n in names]
_DEJAVU = [("DejaVu Sans", ["DejaVuSans-Bold.ttf", "DejaVuSans.ttf"])]
_CJK = [("Noto Sans CJK JP", ["NotoSansCJK-Bold.ttc", "NotoSansCJK-Regular.ttc", "NotoSansCJKjp-Bold.otf"])]
SYSTEM_FONTS = [
    (re.compile(r"[\u0600-\u06FF\u0590-\u05FF]"),
     [("Segoe UI", ["segoeuib.ttf", "segoeui.ttf"]), ("Geeza Pro", ["GeezaPro.ttc"]), *_UNICODE,
      *_NOTO("Arabic", "Hebrew"), *_DEJAVU]),
    (re.compile(r"[\u3040-\u30FF]"),
     [("Yu Gothic", ["YuGothB.ttc", "yugothb.ttc", "msgothic.ttc"]), ("Hiragino Sans", ["Hiragino Sans GB.ttc"]),
      *_UNICODE, *_CJK]),
    (re.compile(r"[\uAC00-\uD7AF]"),
     [("Malgun Gothic", ["malgunbd.ttf", "malgun.ttf"]), ("Apple SD Gothic Neo", ["AppleSDGothicNeo.ttc"]),
      *_UNICODE, *_CJK]),
    (re.compile(r"[\u4E00-\u9FFF]"),
     [("Microsoft YaHei", ["msyhbd.ttc", "msyh.ttc"]), ("PingFang SC", ["PingFang.ttc"]), *_UNICODE, *_CJK]),
    (re.compile(r"[\u0E00-\u0E7F]"),
     [("Leelawadee UI", ["LeelaUIb.ttf", "LeelawUI.ttf"]), ("Thonburi", ["Thonburi.ttc"]), *_UNICODE,
      *_NOTO("Thai")]),
    (re.compile(r"[\u0900-\u097F\u0980-\u09FF]"),
     [("Nirmala UI", ["NirmalaB.ttf", "Nirmala.ttf"]), ("Kohinoor Devanagari", ["KohinoorDevanagari.ttc"]),
      *_UNICODE, *_NOTO("Devanagari", "Bengali")]),
    (re.compile(r"[\u0400-\u04FF\u0370-\u03FF]"),
     [("Segoe UI", ["segoeuib.ttf", "segoeui.ttf"]), ("Arial", ["Arial Bold.ttf", "Arial.ttf"]), *_DEJAVU]),
]
FONT_DIRS = [Path(r"C:\Windows\Fonts"), Path("/System/Library/Fonts"), Path("/System/Library/Fonts/Supplemental"),
             Path("/Library/Fonts"), Path.home() / "Library" / "Fonts", Path("/usr/share/fonts"),
             Path("/usr/local/share/fonts"), Path.home() / ".local" / "share" / "fonts", Path.home() / ".fonts"]
_font_cache: dict[str, Path | None] = {}


def find_system_font(name: str) -> Path | None:
    """A font file by name in the system font folders (Linux keeps them in subfolders)."""
    if name in _font_cache:
        return _font_cache[name]
    found = None
    for folder in FONT_DIRS:
        if not folder.is_dir():
            continue
        direct = folder / name
        if direct.is_file():
            found = direct
            break
        if str(folder).startswith(("/usr", str(Path.home()))):
            found = next(folder.rglob(name), None)
            if found:
                break
    _font_cache[name] = found
    return found


def system_font_for(text: str) -> tuple[str, Path] | None:
    """(family, file) of an installed font for the first script in ``text`` our fonts lack."""
    for pattern, candidates in SYSTEM_FONTS:
        if pattern.search(text):
            for family, files in candidates:
                for name in files:
                    path = find_system_font(name)
                    if path:
                        return family, path
            return None
    return None

DEFAULTS: dict[str, Any] = {
    "style": "short", "minutes": 5,
    "subject": "", "script": "", "terms": [], "language": "", "paragraphs": 1,
    "aspect": "9:16", "source": "auto", "concat": "random", "transition": "none", "clip_max": 5,
    "count": 1, "ai_style": "cinematic, photorealistic, highly detailed",
    "voice": "", "voice_rate": 1.0, "voice_volume": 1.0,
    "music": "random", "music_file": "", "music_volume": 0.2,
    "subtitles": True, "font": "Poppins", "position": "bottom", "position_custom": 70,
    "color": "#FFFFFF", "size": 60, "stroke_color": "#000000", "stroke_width": 1.5,
    "gallery_items": [], "scenes": [],
}

_jobs: dict[str, dict[str, Any]] = {}
_lock = threading.Lock()


class Cancelled(Exception):
    pass


class VideoError(RuntimeError):
    pass


def available() -> bool:
    return FFMPEG.is_file()


# ---------------------------------------------------------------------------
# options
# ---------------------------------------------------------------------------

def clean_options(raw: dict[str, Any]) -> dict[str, Any]:
    """Merge with defaults and clamp every value into its allowed range."""
    opts = {**DEFAULTS, **{k: v for k, v in (raw or {}).items() if k in DEFAULTS}}
    opts["subject"] = str(opts["subject"])[:500].strip()
    opts["script"] = str(opts["script"])[:60000].strip()
    opts["terms"] = [str(t)[:80].strip() for t in (opts["terms"] or []) if str(t).strip()][:20]
    opts["language"] = str(opts["language"] or settings.load()["user_language"] or "en")[:8]
    opts["paragraphs"] = max(1, min(int(opts["paragraphs"] or 1), 10))
    opts["style"] = opts["style"] if opts["style"] in STYLES else "short"
    opts["minutes"] = max(1, min(int(opts["minutes"] or 5), 20))
    opts["aspect"] = opts["aspect"] if opts["aspect"] in ASPECTS else "9:16"
    opts["source"] = opts["source"] if opts["source"] in SOURCES else "auto"
    opts["concat"] = opts["concat"] if opts["concat"] in CONCAT else "random"
    opts["transition"] = opts["transition"] if opts["transition"] in TRANSITIONS else "none"
    opts["clip_max"] = max(2, min(int(opts["clip_max"] or 5), 10))
    opts["count"] = max(1, min(int(opts["count"] or 1), 5))
    opts["voice_rate"] = max(0.5, min(float(opts["voice_rate"] or 1.0), 2.0))
    opts["voice_volume"] = max(0.2, min(float(opts["voice_volume"] or 1.0), 5.0))
    opts["music"] = opts["music"] if opts["music"] in {"none", "random", "file"} else "random"
    opts["music_volume"] = max(0.0, min(float(opts["music_volume"]), 1.0))
    opts["font"] = opts["font"] if opts["font"] in FONTS else "Poppins"
    opts["position"] = opts["position"] if opts["position"] in POSITIONS else "bottom"
    opts["position_custom"] = max(5, min(int(opts["position_custom"] or 70), 95))
    opts["size"] = max(20, min(int(opts["size"] or 60), 160))
    opts["stroke_width"] = max(0.0, min(float(opts["stroke_width"] or 0), 10.0))
    for key in ("color", "stroke_color"):
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", str(opts[key])):
            opts[key] = DEFAULTS[key]
    opts["scenes"] = [s for s in (opts["scenes"] or []) if isinstance(s, dict)][:200]
    opts["gallery_items"] = [str(i) for i in (opts["gallery_items"] or []) if store.valid_id(str(i))][:200]
    return opts


def options_info() -> dict[str, Any]:
    from .engines import voice

    music = sorted(p.name for p in MUSIC_DIR.glob("*") if p.suffix.lower() in {".mp3", ".wav", ".m4a", ".ogg", ".flac"}) \
        if MUSIC_DIR.is_dir() else []
    return {
        "available": available(), "aspects": list(ASPECTS), "sources": list(SOURCES), "concat": list(CONCAT),
        "styles": list(STYLES),
        "transitions": list(TRANSITIONS), "positions": list(POSITIONS), "fonts": list(FONTS),
        "voices": voice.installed()["voices"], "tts_engine": cloud.engine("video_voice")["mode"],
        "image_ready": providers.image_available("video_image"), "pexels": bool(keys.get("pexels_key")),
        "pixabay": bool(keys.get("pixabay_key")), "music": music, "defaults": DEFAULTS,
        "saved": settings.load().get("video_defaults") or {},
    }


# ---------------------------------------------------------------------------
# script and keywords (MoneyPrinterTurbo's "generate script / keywords")
# ---------------------------------------------------------------------------

def _clean_script(text: str) -> str:
    text = re.sub(r"```.*?```", "", text, flags=re.S)
    text = re.sub(r"^\s*(#+|\*\*|title:|script:|narrator:|voiceover:).*$", "", text, flags=re.I | re.M)
    text = re.sub(r"[*_#>`]+", "", text)
    text = re.sub(r"\[[^\]]*\]|\([^)]*(music|scene|cut|sfx)[^)]*\)", "", text, flags=re.I)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def generate_script(subject: str, language: str = "", paragraphs: int = 1) -> str:
    lang = translate.name(language or settings.load()["user_language"])
    prompt = (
        f"Write the voice-over script for a short video about: {subject}\n\n"
        f"Rules:\n- Language: {lang}.\n- Exactly {paragraphs} paragraph(s), each 2-4 sentences.\n"
        "- Start with a strong hook. Spoken, vivid, factual. No title, no headings, no markdown, no emojis,\n"
        "  no stage directions, no 'narrator:' labels - only the words that will be spoken.")
    text = llm.complete([{"role": "system", "content": "You are an award-winning short-form video scriptwriter."},
                         {"role": "user", "content": prompt}], cap="video_script", temperature=0.8, max_tokens=1500)
    return _clean_script(text)


def _json_list(text: str) -> list[str]:
    match = re.search(r"\[.*\]", text, re.S)
    if not match:
        return []
    try:
        data = json.loads(match.group(0))
    except ValueError:
        return []
    return [str(x).strip() for x in data if str(x).strip()]


def generate_terms(subject: str, script: str, amount: int = 5) -> list[str]:
    prompt = (f"Video subject: {subject}\nScript:\n{script[:3000]}\n\n"
              f"Give {amount} short English search terms (1-3 words each) for finding matching stock video "
              "footage. Concrete, visual nouns. Answer only with a JSON array of strings.")
    text = llm.complete([{"role": "user", "content": prompt}], cap="video_script", temperature=0.4, max_tokens=300)
    return _json_list(text)[:amount] or [subject[:40]]


def visual_prompts(subject: str, lines: list[str], style: str) -> list[str]:
    """One English image prompt per scene, for the local image model."""
    numbered = "\n".join(f"{i + 1}. {line}" for i, line in enumerate(lines))
    prompt = (f"Video subject: {subject}\nScenes (spoken text):\n{numbered}\n\n"
              f"For each scene write one English image-generation prompt that shows it visually "
              f"(subject, setting, lighting, camera). No text or letters in the image. Style: {style}. "
              f"Answer only with a JSON array of exactly {len(lines)} strings.")
    text = llm.complete([{"role": "user", "content": prompt}], cap="video_script", temperature=0.6,
                        max_tokens=200 + 120 * len(lines))
    prompts = _json_list(text)
    if len(prompts) < len(lines):
        prompts += [f"{subject}, {style}"] * (len(lines) - len(prompts))
    return prompts[:len(lines)]


# ---------------------------------------------------------------------------
# scenes: sentences + speech timing
# ---------------------------------------------------------------------------

SENTENCE_END = re.compile(r"(?<=[.!?…。！？؟])\s+|\n+")


def split_sentences(script: str) -> list[str]:
    parts = [p.strip() for p in SENTENCE_END.split(script) if p and p.strip()]
    out: list[str] = []
    for part in parts:  # very long sentences become two scenes at a comma
        if len(part) > 220 and "," in part:
            middle = part.find(",", len(part) // 2 - 40)
            if 0 < middle < len(part) - 20:
                out += [part[:middle + 1].strip(), part[middle + 1:].strip()]
                continue
        out.append(part)
    merged: list[str] = []
    for part in out:  # glue tiny fragments ("Yes.") to the previous sentence
        if merged and len(part) < 18:
            merged[-1] += " " + part
        else:
            merged.append(part)
    return merged


def wav_info(data: bytes) -> tuple[int, int, int, bytes]:
    with wave.open(io.BytesIO(data)) as w:
        return w.getframerate(), w.getnchannels(), w.getsampwidth(), w.readframes(w.getnframes())


def _silence(rate: int, channels: int, width: int, seconds: float) -> bytes:
    return b"\x00" * int(rate * seconds) * channels * width


def speak_scenes(scenes: list[dict[str, Any]], opts: dict[str, Any], work: Path,
                 progress: Any = None) -> tuple[Path, float]:
    """Synthesize every scene, write voice.wav and set each scene's start/duration."""
    pause = 0.28
    chunks: list[bytes] = []
    fmt: tuple[int, int, int] | None = None
    cursor = 0.0
    for index, scene in enumerate(scenes):
        if progress:
            progress(index / max(len(scenes), 1))
        voice_id = opts["voice"] if providers.is_local("video_voice") else ""  # cloud voices come from the engine
        wav = providers.tts(scene["text"], voice_id, opts["voice_rate"], 0, opts["language"], cap="video_voice")
        rate, channels, width, frames = wav_info(wav)
        if fmt is None:
            fmt = (rate, channels, width)
        elif fmt != (rate, channels, width):
            raise VideoError("video.voice_format_changed")
        seconds = len(frames) / (rate * channels * width)
        scene["start"], scene["duration"] = round(cursor, 3), round(seconds + pause, 3)
        chunks += [frames, _silence(rate, channels, width, pause)]
        cursor += seconds + pause
    if fmt is None:
        raise VideoError("video.no_script")
    out = work / "voice.wav"
    with wave.open(str(out), "wb") as w:
        w.setframerate(fmt[0])
        w.setnchannels(fmt[1])
        w.setsampwidth(fmt[2])
        w.writeframes(b"".join(chunks))
    return out, cursor


# ---------------------------------------------------------------------------
# footage
# ---------------------------------------------------------------------------

def _orientation(aspect: str) -> str:
    return {"9:16": "portrait", "16:9": "landscape"}.get(aspect, "square")


def search_pexels(term: str, aspect: str, min_seconds: float) -> list[dict[str, Any]]:
    key = keys.get("pexels_key")
    if not key:
        return []
    response = requests.get("https://api.pexels.com/videos/search", timeout=25, headers={"Authorization": key, **UA},
                            params={"query": term, "per_page": 20, "orientation": _orientation(aspect)})
    if response.status_code >= 400:
        return []
    width, height = ASPECTS[aspect]
    found = []
    for video in response.json().get("videos", []):
        if video.get("duration", 0) < min_seconds:
            continue
        files = [f for f in video.get("video_files", []) if f.get("file_type") == "video/mp4" and f.get("width")]
        if not files:
            continue
        # the smallest file that still covers the frame, else the largest available
        good = [f for f in files if min(f["width"], f["height"]) >= min(width, height) * 0.9]
        pick = min(good, key=lambda f: f["width"] * f["height"]) if good else max(files, key=lambda f: f["width"])
        found.append({"id": f"pexels-{video['id']}", "url": pick["link"], "duration": video["duration"],
                      "source": "pexels", "credit": (video.get("user") or {}).get("name", ""), "page": video.get("url")})
    return found


def search_pixabay(term: str, aspect: str, min_seconds: float) -> list[dict[str, Any]]:
    key = keys.get("pixabay_key")
    if not key:
        return []
    response = requests.get("https://pixabay.com/api/videos/", timeout=25, headers=UA,
                            params={"key": key, "q": term[:100], "per_page": 20, "safesearch": "true"})
    if response.status_code >= 400:
        return []
    found = []
    for hit in response.json().get("hits", []):
        if hit.get("duration", 0) < min_seconds:
            continue
        videos = hit.get("videos", {})
        pick = videos.get("large") if (videos.get("large") or {}).get("url") else videos.get("medium")
        if pick and pick.get("url"):
            found.append({"id": f"pixabay-{hit['id']}", "url": pick["url"], "duration": hit["duration"],
                          "source": "pixabay", "credit": hit.get("user", ""), "page": hit.get("pageURL")})
    return found


def _download_clip(clip: dict[str, Any]) -> Path:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    target = CACHE_DIR / (re.sub(r"[^a-z0-9-]", "", clip["id"].lower()) + ".mp4")
    if target.is_file() and target.stat().st_size > 10_000:
        return target
    tmp = target.with_suffix(".part")
    with requests.get(clip["url"], stream=True, timeout=60, headers=UA) as response:
        response.raise_for_status()
        with open(tmp, "wb") as handle:
            for block in response.iter_content(1 << 20):
                handle.write(block)
    tmp.replace(target)
    return target


def _media_path(media: dict[str, Any], work: Path) -> Path:
    """A plain file ffmpeg can read for a scene's media entry."""
    kind = media.get("ref", "")
    if media.get("cache"):
        path = CACHE_DIR / Path(media["cache"]).name
        if path.is_file():
            return path
        if media.get("url") and media.get("kind") == "image":
            from . import documentary

            return documentary.download_image({"id": Path(media["cache"]).stem, "url": media["url"]}, CACHE_DIR)
        if media.get("url"):
            return _download_clip({"id": Path(media["cache"]).stem, "url": media["url"]})
        raise VideoError("video.media_missing")
    if media.get("gallery"):
        item_id, name = media["gallery"], media.get("file") or ""
        meta = store.get_item(item_id)
        name = name or next((f for f in meta.get("files", []) if f.lower().endswith(
            (".png", ".jpg", ".jpeg", ".webp", ".mp4", ".mov", ".webm"))), "")
        if not name:
            raise VideoError("video.media_missing")
        out = work / f"g-{item_id}-{Path(name).name}"
        if not out.exists():
            out.write_bytes(store.item_file(item_id, name))
        return out
    raise VideoError(f"video.media_missing:{kind}")


def _is_image(path: Path) -> bool:
    return path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp", ".bmp"}


def online() -> bool:
    try:
        requests.head("https://api.pexels.com", timeout=4)
        return True
    except requests.RequestException:
        return False


def gather_media(project: dict[str, Any], work: Path, check: Any, progress: Any = None) -> None:
    """Fill ``scene["media"]`` for every scene that has none yet."""
    opts = project["options"]
    scenes = project["scenes"]
    todo = [s for s in scenes if not s.get("media")]
    if not todo:
        return
    source = opts["source"]
    is_online = online() if source in {"auto", "pexels", "pixabay", "wikimedia"} else False
    painter = providers.image_available("video_image")
    if source == "auto":
        if (keys.get("pexels_key") or keys.get("pixabay_key")) and is_online:
            source = "stock"
        elif opts.get("style") == "documentary" and is_online:
            source = "wikimedia"  # real photos, maps and artworks suit a documentary best
        else:
            source = "ai" if painter or not is_online else "wikimedia"
    if source in {"pexels", "pixabay", "stock"}:
        _gather_stock(project, todo, source, check, progress)
        todo = [s for s in todo if not s.get("media")]
        if todo:
            source = "ai" if painter else "wikimedia"  # whatever stock could not cover
    if source == "wikimedia" and todo:
        from . import documentary

        documentary.gather_commons(project, todo, CACHE_DIR, check, progress)
        todo = [s for s in todo if not s.get("media")]
        if todo and painter:
            source = "ai"
        elif todo:
            _reuse_media(scenes, todo)  # a few photos did not arrive: reuse others rather than fail the video
    if source == "gallery":
        pool = [i for i in store.list_items("image") + store.list_items("video") if not i.get("locked")]
        picks = [i for i in pool if i["id"] in set(opts.get("gallery_items") or [])] or pool
        if not picks:
            raise VideoError("video.gallery_empty")
        for index, scene in enumerate(todo):
            item = picks[index % len(picks)] if opts["concat"] == "sequential" else random.choice(picks)
            scene["media"] = [{"gallery": item["id"], "kind": item["kind"]}]
        return
    if source == "ai" and todo:
        if not providers.image_available("video_image"):
            raise VideoError("video.no_footage_source")
        width, height = ASPECTS[opts["aspect"]]
        scale = 1344 / max(width, height)
        w, h = int(width * scale) // 16 * 16, int(height * scale) // 16 * 16
        prompts = [s.get("prompt") for s in todo]
        if not all(prompts):
            generated = visual_prompts(opts["subject"] or opts["script"][:80], [s["text"] for s in todo], opts["ai_style"])
            for scene, prompt in zip(todo, generated, strict=False):
                scene["prompt"] = scene.get("prompt") or prompt
        for index, scene in enumerate(todo):
            check()
            if progress:
                progress(index / len(todo), scene["prompt"])
            png = providers.image(scene["prompt"], w, h, cap="video_image")[0]
            item = providers.save_image(png, scene["prompt"], by="video", extra={"video": project["id"]})
            scene["media"] = [{"gallery": item["id"], "kind": "image"}]


def footage_possible(project: dict[str, Any]) -> bool:
    """Can any scene get a picture? (Offline without an image model and without own media: no.)"""
    opts = project["options"]
    if all(s.get("media") for s in project["scenes"]) or opts["source"] == "gallery":
        return True
    if providers.image_available("video_image"):
        return True
    if opts["source"] == "ai":
        return False
    try:
        requests.head("https://commons.wikimedia.org", timeout=6, headers=UA)
        return True
    except requests.RequestException:
        return online()


def _reuse_media(scenes: list[dict[str, Any]], todo: list[dict[str, Any]]) -> None:
    """Give scenes without footage the footage of other scenes (in turn); fail only when there is none."""
    have = [m for s in scenes for m in (s.get("media") or [])]
    if not have:
        raise VideoError("video.no_footage_source")
    for index, scene in enumerate(todo):
        scene["media"] = [dict(have[index % len(have)])]


def _gather_stock(project: dict[str, Any], todo: list[dict[str, Any]], source: str, check: Any,
                  progress: Any) -> None:
    opts = project["options"]
    terms = opts["terms"] or [opts["subject"]]
    clip_max = opts["clip_max"]
    engines = {"pexels": [search_pexels], "pixabay": [search_pixabay],
               "stock": [search_pexels, search_pixabay]}[source]
    pool: list[dict[str, Any]] = []
    seen: set[str] = set()
    for term in terms:
        check()
        for engine in engines:
            try:
                for clip in engine(term, opts["aspect"], min(clip_max, 4)):
                    if clip["id"] not in seen:
                        seen.add(clip["id"])
                        pool.append({**clip, "term": term})
            except requests.RequestException:
                continue
    if not pool:
        return
    if opts["concat"] == "random":
        random.shuffle(pool)
    need = sum(max(1, math.ceil(s["duration"] / clip_max)) for s in todo)
    cursor = 0
    done = 0
    for scene in todo:
        media = []
        for _ in range(max(1, math.ceil(scene["duration"] / clip_max))):
            check()
            clip = pool[cursor % len(pool)]
            cursor += 1
            try:
                path = _download_clip(clip)
            except requests.RequestException:
                continue
            media.append({"cache": path.name, "url": clip["url"], "source": clip["source"], "credit": clip["credit"],
                          "page": clip.get("page"), "term": clip["term"], "kind": "video",
                          "start": round(random.uniform(0, max(0.0, clip["duration"] - clip_max - 0.5)), 2)
                          if opts["concat"] == "random" else 0.0})
            done += 1
            if progress:
                progress(done / max(need, 1), clip["term"])
        scene["media"] = media


# ---------------------------------------------------------------------------
# ffmpeg
# ---------------------------------------------------------------------------

_procs: dict[str, subprocess.Popen] = {}


def ffmpeg(args: list[str], cwd: Path, job_id: str = "", timeout: float = 3600) -> str:
    if not available():
        raise VideoError("video.ffmpeg_missing")
    command = [str(FFMPEG), "-hide_banner", "-loglevel", "error", "-y", *args]
    proc = subprocess.Popen(command, cwd=str(cwd), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            stdin=subprocess.DEVNULL, creationflags=procs.NO_WINDOW)
    if job_id:
        _procs[job_id] = proc
    try:
        _, err = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        raise VideoError("video.ffmpeg_timeout") from None
    finally:
        _procs.pop(job_id, None)
    if proc.returncode != 0:
        if job_id and _jobs.get(job_id, {}).get("cancel"):
            raise Cancelled
        raise VideoError("video.ffmpeg_failed: " + err.decode("utf-8", "replace")[-600:])
    return err.decode("utf-8", "replace")


def probe_duration(path: Path) -> float:
    proc = subprocess.run([str(FFMPEG), "-hide_banner", "-i", str(path)], capture_output=True,
                          creationflags=procs.NO_WINDOW, timeout=60)
    match = re.search(r"Duration: (\d+):(\d+):([\d.]+)", proc.stderr.decode("utf-8", "replace"))
    if not match:
        return 0.0
    h, m, s = match.groups()
    return int(h) * 3600 + int(m) * 60 + float(s)


def _segment(source: Path, out: Path, seconds: float, start: float, width: int, height: int, index: int,
             job_id: str, cwd: Path) -> None:
    fit = (f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},"
           f"setsar=1,fps={FPS},format=yuv420p")
    if _is_image(source):
        frames = max(int(seconds * FPS), 2)
        # Ken Burns: alternate slow zoom-in / zoom-out and a gentle drift
        big_w, big_h = int(width * 1.5) // 2 * 2, int(height * 1.5) // 2 * 2
        zoom_in = index % 2 == 0
        z = f"min(1+0.12*on/{frames},1.12)" if zoom_in else f"max(1.12-0.12*on/{frames},1.0)"
        drift = ["iw/2-(iw/zoom/2)", f"(iw-iw/zoom)*on/{frames}", f"(iw-iw/zoom)*(1-on/{frames})"][index % 3]
        vf = (f"scale={big_w}:{big_h}:force_original_aspect_ratio=increase,crop={big_w}:{big_h},"
              f"zoompan=z='{z}':x='{drift}':y='ih/2-(ih/zoom/2)':d={frames}:s={width}x{height}:fps={FPS},"
              "setsar=1,scale=out_range=tv,format=yuv420p")
        args = ["-i", str(source), "-vf", vf]  # one still frame in, zoompan makes `frames` out
    else:
        args = ["-ss", f"{max(start, 0):.3f}", "-stream_loop", "-1", "-t", f"{seconds:.3f}", "-i", str(source),
                "-vf", fit]
    ffmpeg([*args, "-an", "-t", f"{seconds:.3f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
            "-r", str(FPS), str(out)], cwd, job_id)


def _segments(project: dict[str, Any], work: Path, job_id: str, check: Any, progress: Any) -> list[tuple[Path, float]]:
    opts = project["options"]
    width, height = ASPECTS[opts["aspect"]]
    transition = 0.5 if opts["transition"] != "none" else 0.0
    plan: list[tuple[Path, float, float]] = []
    for scene in project["scenes"]:
        media = scene.get("media") or []
        if not media:
            raise VideoError("video.scene_without_media")
        pieces = len(media)
        each = scene["duration"] / pieces
        for entry in media:
            plan.append((_media_path(entry, work), each, float(entry.get("start") or 0.0)))
    out: list[tuple[Path, float]] = []
    for index, (source, seconds, start) in enumerate(plan):
        check()
        progress(index / len(plan))
        extra = transition if index < len(plan) - 1 else 0.0  # xfade overlaps eat into the next clip
        target = work / f"seg{index:03d}.mp4"
        _segment(source, target, seconds + extra, start, width, height, index, job_id, work)
        out.append((target, seconds + extra))
    return out


def _join(segments: list[tuple[Path, float]], opts: dict[str, Any], work: Path, job_id: str) -> Path:
    out = work / "joined.mp4"
    names = TRANSITIONS[opts["transition"]]
    if not names or len(segments) == 1:
        (work / "list.txt").write_text("".join(f"file '{p.name}'\n" for p, _ in segments), "utf-8")
        ffmpeg(["-f", "concat", "-safe", "0", "-i", "list.txt", "-c", "copy", out.name], work, job_id)
        return out
    duration = 0.5
    args: list[str] = []
    for path, _ in segments:
        args += ["-i", path.name]
    graph, last, offset = [], "[0:v]", 0.0
    for index in range(1, len(segments)):
        offset += segments[index - 1][1] - duration
        name = random.choice(names)
        label = f"[x{index}]"
        graph.append(f"{last}[{index}:v]xfade=transition={name}:duration={duration}:offset={offset:.3f}{label}")
        last = label
    (work / "xfade.txt").write_text(";\n".join(graph), "utf-8")
    ffmpeg([*args, "-/filter_complex", "xfade.txt", "-map", last, "-c:v", "libx264", "-preset", "veryfast",
            "-crf", "18", "-r", str(FPS), "-pix_fmt", "yuv420p", out.name], work, job_id, timeout=7200)
    return out


def _ass_color(hex_color: str, alpha: int = 0) -> str:
    r, g, b = hex_color[1:3], hex_color[3:5], hex_color[5:7]
    return f"&H{alpha:02X}{b}{g}{r}".upper()


def _wrap(text: str, limit: int) -> list[str]:
    words, lines, line = text.split(), [], ""
    for word in words:
        if line and len(line) + 1 + len(word) > limit:
            lines.append(line)
            line = word
        else:
            line = f"{line} {word}".strip()
    if line:
        lines.append(line)
    return lines or [text]


def _ts(seconds: float) -> str:
    cs = max(int(round(seconds * 100)), 0)
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def subtitle_font(text: str, chosen: str, work: Path) -> str:
    """Copy the font file(s) into the working dir and return the family name."""
    fonts = work / "fonts"
    fonts.mkdir(exist_ok=True)
    system = system_font_for(text)
    if system:
        family, source = system
        shutil.copy2(source, fonts / source.name)
        return family
    source = FONTS_DIR / FONTS[chosen]
    if source.is_file():
        shutil.copy2(source, fonts / source.name)
    return chosen


def write_subtitles(project: dict[str, Any], work: Path) -> Path:
    opts = project["options"]
    width, height = ASPECTS[opts["aspect"]]
    family = subtitle_font(" ".join(s["text"] for s in project["scenes"]), opts["font"], work)
    size = int(opts["size"] * (width / 1080))
    align, margin = {"bottom": (2, int(height * 0.12)), "center": (5, 0), "top": (8, int(height * 0.08))}.get(
        opts["position"], (2, int(height * (1 - opts["position_custom"] / 100))))
    chars = max(12, int(width / (size * 0.55)))
    style = (f"Style: Default,{family},{size},{_ass_color(opts['color'])},{_ass_color(opts['color'])},"
             f"{_ass_color(opts['stroke_color'])},{_ass_color('#000000', 0x80)},1,0,0,0,100,100,0,0,1,"
             f"{opts['stroke_width'] * width / 1080:.1f},{1 if opts['stroke_width'] else 0},{align},"
             f"{int(width * 0.06)},{int(width * 0.06)},{margin},1")
    lines = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {width}", f"PlayResY: {height}",
             "WrapStyle: 2", "ScaledBorderAndShadow: yes", "", "[V4+ Styles]",
             "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, "
             "Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
             "Alignment, MarginL, MarginR, MarginV, Encoding", style, "", "[Events]",
             "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
    for scene in project["scenes"]:
        wrapped = _wrap(scene["text"], chars)
        # show two lines at a time, timed by their share of the characters
        blocks = ["\\N".join(wrapped[i:i + 2]) for i in range(0, len(wrapped), 2)]
        spoken = max(scene["duration"] - 0.28, 0.4)
        total = sum(len(b) for b in blocks) or 1
        start = scene["start"]
        for block in blocks:
            end = start + spoken * len(block) / total
            text = block.replace("{", "(").replace("}", ")")
            lines.append(f"Dialogue: 0,{_ts(start)},{_ts(end)},Default,,0,0,0,,{text}")
            start = end
    out = work / "subs.ass"
    out.write_text("\n".join(lines) + "\n", "utf-8-sig")
    return out


def thumbnail_font(project: dict[str, Any]) -> Path:
    text = (project["options"].get("subject") or "") + " ".join(s["text"] for s in project["scenes"][:3])
    system = system_font_for(text)
    return system[1] if system else FONTS_DIR / FONTS["Anton"]


def pick_music(opts: dict[str, Any], work: Path) -> Path | None:
    if opts["music"] == "none":
        return None
    candidates: list[Path] = []
    if opts["music"] == "file" and opts["music_file"]:
        name = str(opts["music_file"])
        if name.startswith("gallery:"):
            item_id = name.split(":", 1)[1]
            meta = store.get_item(item_id)
            audio = next((f for f in meta.get("files", []) if f.lower().endswith((".mp3", ".wav", ".m4a", ".ogg"))), "")
            if audio:
                out = work / f"music{Path(audio).suffix}"
                out.write_bytes(store.item_file(item_id, audio))
                return out
        path = MUSIC_DIR / Path(name).name
        if path.is_file():
            return path
    if MUSIC_DIR.is_dir():
        candidates = [p for p in MUSIC_DIR.iterdir() if p.suffix.lower() in {".mp3", ".wav", ".m4a", ".ogg", ".flac"}]
    return random.choice(candidates) if candidates else None


def _mix_and_finish(project: dict[str, Any], joined: Path, voice: Path, total: float, work: Path, job_id: str,
                    out: Path) -> None:
    opts = project["options"]
    music = pick_music(opts, work)
    if music is None and opts["music"] == "random":
        from . import documentary

        try:
            music = documentary.ambient_music(work, ffmpeg, job_id)
        except VideoError:
            music = None
    args = ["-i", joined.name, "-i", voice.name]
    graph = [f"[1:a]volume={opts['voice_volume']:.2f},aresample=48000,asplit=2[v1][v2]"]
    if music is not None:
        args += ["-stream_loop", "-1", "-i", str(music)]
        fade_at = max(total - 1.5, 0)
        graph.append(f"[2:a]aresample=48000,volume={opts['music_volume']:.2f},afade=t=out:st={fade_at:.2f}:d=1.5[m]")
        # duck the music under the voice
        graph.append("[m][v2]sidechaincompress=threshold=0.03:ratio=6:attack=15:release=350[md]")
        graph.append("[v1][md]amix=inputs=2:duration=first:normalize=0[a]")
    else:
        graph.append("[v2]anullsink")
        graph.append("[v1]anull[a]")
    video_chain = "[0:v]null"
    if opts["subtitles"]:
        write_subtitles(project, work)
        video_chain = "[0:v]ass=subs.ass:fontsdir=fonts"
    graph.append(f"{video_chain}[v]")
    (work / "final.txt").write_text(";\n".join(graph), "utf-8")
    ffmpeg([*args, "-/filter_complex", "final.txt", "-map", "[v]", "-map", "[a]", "-t", f"{total + 0.3:.3f}",
            "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p", "-color_range", "tv",
            "-r", str(FPS), "-c:a", "aac", "-b:a", "192k", "-ac", "2", "-movflags", "+faststart", str(out)], work, job_id, timeout=7200)


# ---------------------------------------------------------------------------
# jobs
# ---------------------------------------------------------------------------

def build_project(opts: dict[str, Any]) -> dict[str, Any]:
    """Scenes from the options: the user's scenes when editing, else from the script."""
    project = {"id": uuid.uuid4().hex[:10], "options": opts, "scenes": []}
    if opts["scenes"]:
        for scene in opts["scenes"]:
            text = str(scene.get("text") or "").strip()
            if text:
                project["scenes"].append({"text": text[:1000], "prompt": str(scene.get("prompt") or "")[:600],
                                          "media": scene.get("media") or [],
                                          **({"chapter": str(scene["chapter"])[:120]} if scene.get("chapter") else {})})
    return project


def _run(job: dict[str, Any], opts: dict[str, Any]) -> None:
    job_id = job["id"]
    work = paths.TMP_DIR / f"video-{job_id}"
    work.mkdir(parents=True, exist_ok=True)

    def check() -> None:
        if job.get("cancel"):
            raise Cancelled

    def stage(name: str, base: float, span: float):
        def report(fraction: float, detail: str = "") -> None:
            job.update(stage=name, percent=round(min(base + span * fraction, 99.0), 1), detail=str(detail)[:120])
        report(0)
        return report

    try:
        project = build_project(opts)
        if not project["scenes"]:
            if not opts["script"]:
                if not opts["subject"]:
                    raise VideoError("video.no_subject")
                if opts["style"] == "documentary":
                    from . import documentary

                    opts["script"] = documentary.as_script(documentary.write_documentary(
                        opts["subject"], opts["language"], opts["minutes"], stage("script", 0, 8)))
                else:
                    stage("script", 0, 6)
                    opts["script"] = generate_script(opts["subject"], opts["language"], opts["paragraphs"])
            from . import documentary

            project["scenes"] = documentary.scenes_from_script(opts["script"])
        if not project["scenes"]:
            raise VideoError("video.no_script")
        if not opts["terms"] and opts["source"] in {"auto", "pexels", "pixabay"} and \
                (keys.get("pexels_key") or keys.get("pixabay_key")):
            stage("terms", 6, 2)
            opts["terms"] = generate_terms(opts["subject"] or opts["script"][:120], opts["script"] or
                                           " ".join(s["text"] for s in project["scenes"]))
        check()
        if not footage_possible(project):  # say so now, not after minutes of narration
            raise VideoError("video.no_footage_source")
        if providers.is_local("video_voice"):
            voice, total = speak_scenes(project["scenes"], opts, work, stage("voice", 8, 12))
        else:  # cloud voices: whole paragraphs per request, waits out rate limits
            from . import documentary

            voice, total = documentary.speak_batched(project["scenes"], opts, work, stage("voice", 8, 12), check)
        check()
        gather_media(project, work, check, stage("footage", 20, 35))
        check()
        results = []
        variants = opts["count"]
        for variant in range(variants):
            span = 45 / variants
            base = 55 + span * variant
            if variant:  # a different cut of the same footage for each extra variant
                for scene in project["scenes"]:
                    random.shuffle(scene["media"])
            segments = _segments(project, work, job_id, check, stage("render", base, span * 0.6))
            joined = _join(segments, opts, work, job_id)
            stage("finish", base + span * 0.6, span * 0.4)
            final = work / f"final-{variant}.mp4"
            _mix_and_finish(project, joined, voice, total, work, job_id, final)
            thumb = work / f"thumb-{variant}.jpg"
            ffmpeg(["-ss", f"{min(1.0, total / 3):.2f}", "-i", final.name, "-frames:v", "1", "-q:v", "3",
                    thumb.name], work, job_id)
            saved_project = {"version": 1, "options": {k: v for k, v in opts.items() if k != "scenes"},
                             "scenes": project["scenes"], "duration": round(total, 2)}
            title = (opts["subject"] or project["scenes"][0]["text"])[:80]
            credits = sorted({f"{m.get('credit')} ({m.get('source')})" + (f" {m['page']}" if m.get("page") else "")
                              for s in project["scenes"] for m in s.get("media", []) if m.get("credit")})
            stage("youtube", base + span * 0.95, span * 0.05)
            from . import documentary

            pack = documentary.youtube_pack(project, final, total, work, ffmpeg, thumbnail_font(project), credits,
                                            job_id, clean=joined)
            if opts["aspect"] == "9:16":
                pack.pop("youtube-thumbnail.jpg", None)  # Shorts use a frame of the video itself
            item = store.add_item("video", {"video.mp4": final.read_bytes(), "thumb.jpg": thumb.read_bytes(),
                                            "project.json": json.dumps(saved_project, ensure_ascii=False).encode(),
                                            **pack},
                                  {"title": title, "subject": opts["subject"], "duration": round(total, 1),
                                   "aspect": opts["aspect"], "text": " ".join(s["text"] for s in project["scenes"]),
                                   "credits": credits[:40], "variant": variant + 1})
            results.append(item["id"])
            for path in work.glob("seg*.mp4"):
                path.unlink(missing_ok=True)
        job.update(status="completed", percent=100, stage="done", items=results, finished=time.time(),
                   script=opts["script"], terms=opts["terms"])
    except Cancelled:
        job.update(status="cancelled", finished=time.time())
    except (VideoError, providers.ProviderError, llm.Unavailable) as exc:
        key = getattr(exc, "reason", None) or str(exc)
        job.update(status="failed", error=str(key)[:600], finished=time.time(), script=opts.get("script", ""))
    except Exception as exc:  # noqa: BLE001
        job.update(status="failed", error=f"{type(exc).__name__}: {exc}"[:600], finished=time.time(),
                   script=opts.get("script", ""))
    finally:
        shutil.rmtree(work, ignore_errors=True)


def start(raw: dict[str, Any]) -> dict[str, Any]:
    if not available():
        raise VideoError("video.ffmpeg_missing")
    opts = clean_options(raw)
    with _lock:
        if any(j["status"] == "running" for j in _jobs.values()):
            raise VideoError("video.busy")
        job = {"id": uuid.uuid4().hex[:12], "status": "running", "percent": 0.0, "stage": "queued",
               "created": time.time(), "subject": opts["subject"], "items": []}
        _jobs[job["id"]] = job
    saved = {k: v for k, v in opts.items() if k not in {"subject", "script", "terms", "scenes"}}
    settings.save({"video_defaults": saved})
    threading.Thread(target=_run, args=(job, opts), name=f"video-{job['id']}", daemon=True).start()
    return dict(job)


def job(job_id: str) -> dict[str, Any]:
    data = _jobs.get(job_id)
    return dict(data) if data else {"id": job_id, "status": "missing"}


def current() -> dict[str, Any] | None:
    live = [j for j in _jobs.values() if j["status"] == "running" or time.time() - j.get("finished", 0) < 8]
    return dict(max(live, key=lambda j: j["created"])) if live else None


def cancel(job_id: str) -> None:
    data = _jobs.get(job_id)
    if data and data["status"] == "running":
        data["cancel"] = True
        proc = _procs.get(job_id)
        if proc and proc.poll() is None:
            proc.kill()


def wait(job_id: str, timeout: float = 3600, on_progress: Any = None) -> dict[str, Any]:
    deadline = time.time() + timeout
    while time.time() < deadline:
        data = job(job_id)
        if on_progress:
            on_progress(data)
        if data["status"] != "running":
            return data
        time.sleep(1.0)
    cancel(job_id)
    return job(job_id)
