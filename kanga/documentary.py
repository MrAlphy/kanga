"""Long-form video production: documentaries for a YouTube channel.

The short-video pipeline in :mod:`video` writes, speaks, illustrates and
renders. This module adds what long videos need:

* :func:`write_documentary` - an outline, then each chapter written on its
  own, so even a small local model (Gemma 4 E4B) keeps a 5-15 minute
  narration coherent;
* :func:`speak_batched` - cloud voices (Gemini, OpenAI, ElevenLabs...) are
  asked for whole paragraphs instead of single sentences: far fewer requests
  (free tiers allow only a few per minute), automatic waiting on rate limits,
  and subtitle timing recovered by snapping sentence boundaries to the pauses
  in the speech;
* :func:`gather_commons` - freely licensed photos and artworks from Wikimedia
  Commons, no API key, commercial-use licences only, with attribution;
* :func:`ambient_music` - a soft generated music bed when no music is on the
  drive (generated here, so there is nothing to license);
* :func:`youtube_pack` - title, description with chapters and credits, tags,
  an .srt subtitle file and a 1280x720 thumbnail with the title on it.
"""

from __future__ import annotations

import html
import io
import json
import re
import time
import wave
from pathlib import Path
from typing import Any

import requests

from . import providers, settings, translate
from .engines import llm

COMMONS_API = "https://commons.wikimedia.org/w/api.php"
UA = {"User-Agent": "Kanga/1.0 (portable AI studio; https://github.com/mrtoksik78/kanga)"}
WORDS_PER_MINUTE = 140
# Licences that allow use in a monetised video (attribution / share-alike are fine, NC / ND are not).
LICENCE_OK = re.compile(r"^(cc0|cc[ -]by(-sa)?( \d\.\d)?|public domain|pd\b|pdm|no restrictions)", re.I)
LICENCE_BAD = re.compile(r"\bnc\b|\bnd\b|non-?commercial|no ?deriv|fair use", re.I)


class Cancelled(Exception):
    pass


# ---------------------------------------------------------------------------
# script
# ---------------------------------------------------------------------------

def _json_list(text: str) -> list[Any]:
    match = re.search(r"\[.*\]", text, re.S)
    if not match:
        return []
    try:
        data = json.loads(match.group(0))
    except ValueError:
        return []
    return data if isinstance(data, list) else []


def _clean(text: str) -> str:
    from .video import _clean_script

    return _clean_script(text)


def outline(subject: str, language: str, chapters: int) -> list[str]:
    lang = translate.name(language)
    prompt = (f"Plan a YouTube documentary about: {subject}\n"
              f"Give exactly {chapters} chapter titles in {lang}, in story order: open with a gripping hook, "
              "build through the key events or ideas, end with a reflective conclusion. Short titles "
              "(2-6 words). Answer only with a JSON array of strings.")
    text = llm.complete([{"role": "system", "content": "You are an experienced documentary producer."},
                         {"role": "user", "content": prompt}], cap="video_script", temperature=0.6, max_tokens=400)
    titles = [str(t).strip().strip("#*").strip() for t in _json_list(text) if str(t).strip()]
    if len(titles) < 2:
        titles = [f"{subject} ({i + 1})" for i in range(chapters)]
    return titles[:chapters]


def write_documentary(subject: str, language: str, minutes: float,
                      progress: Any = None) -> list[dict[str, str]]:
    """[{title, text}] - an outline, then every chapter written with the story so far in mind."""
    language = language or settings.load()["user_language"]
    lang = translate.name(language)
    chapters = max(3, min(10, round(minutes * 0.9) + 2))
    words = max(80, int(minutes * WORDS_PER_MINUTE * 1.15 / chapters))
    titles = outline(subject, language, chapters)
    out: list[dict[str, str]] = []
    for index, title in enumerate(titles):
        if progress:
            progress(index / len(titles), title)
        before = out[-1]["text"][-400:] if out else ""
        role = ("the opening: start with a striking, concrete hook that makes the viewer stay" if index == 0 else
                "the closing: tie the story together and end with a memorable final thought"
                if index == len(titles) - 1 else "a middle chapter: move the story forward")
        prompt = (f"Documentary: {subject}\nAll chapters: {'; '.join(titles)}\n"
                  f"Write chapter {index + 1}, \"{title}\" - {role}.\n"
                  + (f"The previous chapter ended with: \"{before}\"\n" if before else "")
                  + f"Rules: {lang}; {int(words * 0.9)}-{int(words * 1.1)} words; 2-4 paragraphs; the calm, vivid voice of a documentary "
                  "narrator; concrete details, places and people; only well-established facts - leave out exact "
                  "figures and dates you are not sure of; do not repeat earlier chapters; no title, no headings, "
                  "no markdown, no stage directions - only the words that will be spoken.")
        text = llm.complete([{"role": "system", "content": "You write narration for award-winning documentaries."},
                             {"role": "user", "content": prompt}], cap="video_script", temperature=0.75,
                            max_tokens=min(4000, words * 3 + 200))
        text = _clean(text)
        if text:
            out.append({"title": title, "text": text})
    if not out:
        from .video import VideoError

        raise VideoError("video.no_script")
    # Small models often write short: expand the shortest chapters until the length is close to what was asked.
    target = minutes * WORDS_PER_MINUTE
    for _ in range(len(out)):
        total = sum(len(p["text"].split()) for p in out)
        if total >= target * 0.9:
            break
        part = min(out, key=lambda p: len(p["text"].split()))
        if progress:
            progress(0.95, part["title"])
        want = len(part["text"].split()) + int(target - total) + 20
        longer = _clean(llm.complete([
            {"role": "system", "content": "You write narration for award-winning documentaries."},
            {"role": "user", "content": f"Documentary: {subject}\nChapter \"{part['title']}\":\n{part['text']}\n\n"
                                        f"Rewrite this chapter in {lang} at about {want} words: keep everything, add "
                                        "vivid, concrete, well-established details. Only the spoken words."}],
            cap="video_script", temperature=0.7, max_tokens=min(4000, want * 3 + 200)))
        if len(longer.split()) <= len(part["text"].split()):
            break
        part["text"] = longer
    return out


HEADING = re.compile(r"^\s*#{1,3}\s*(.+?)\s*#*\s*$")


def as_script(parts: list[dict[str, str]]) -> str:
    """Chapters as an editable script: '## Title' lines mark the chapters (they are not spoken)."""
    return "\n\n".join(f"## {p['title']}\n{p['text']}" for p in parts)


def scenes_from_script(script: str) -> list[dict[str, Any]]:
    """Scenes (one per sentence); a '## Title' line starts a chapter on the next sentence."""
    from .video import split_sentences

    scenes: list[dict[str, Any]] = []
    chapter, block = "", []

    def flush() -> None:
        nonlocal chapter
        for index, sentence in enumerate(split_sentences("\n".join(block))):
            scenes.append({"text": sentence, "prompt": "", "media": [],
                           **({"chapter": chapter} if chapter and index == 0 else {})})
            if index == 0:
                chapter = ""

    for line in script.splitlines():
        match = HEADING.match(line)
        if match:
            flush()
            block, chapter = [], match.group(1).strip("*_ ")[:120]
        else:
            block.append(line)
    flush()
    return scenes


# ---------------------------------------------------------------------------
# speech for cloud voices: few requests, retries, timing from the pauses
# ---------------------------------------------------------------------------

def _pcm_levels(frames: bytes, rate: int, channels: int, width: int, window: float = 0.02):
    import numpy as np

    dtype = {1: np.int8, 2: np.int16, 4: np.int32}.get(width, np.int16)
    samples = np.frombuffer(frames, dtype=dtype).astype(np.float32)
    if channels > 1:
        samples = samples[: len(samples) // channels * channels].reshape(-1, channels).mean(axis=1)
    step = max(int(rate * window), 1)
    usable = len(samples) // step * step
    if not usable:
        return np.zeros(0), window
    blocks = samples[:usable].reshape(-1, step)
    return np.sqrt((blocks ** 2).mean(axis=1)), window


def pauses(frames: bytes, rate: int, channels: int, width: int) -> list[float]:
    """Centres (seconds) of the silent stretches of at least ~0.12 s."""
    import numpy as np

    levels, window = _pcm_levels(frames, rate, channels, width)
    if not len(levels):
        return []
    loud = np.percentile(levels, 90) or 1.0
    quiet = levels < max(loud * 0.06, 1.0)
    out, start = [], None
    for index, flag in enumerate(quiet):
        if flag and start is None:
            start = index
        elif not flag and start is not None:
            if index - start >= 6:
                out.append((start + index) / 2 * window)
            start = None
    return out


def split_timing(texts: list[str], seconds: float, gaps: list[float]) -> list[float]:
    """Durations for consecutive sentences spoken in one take: share of characters,
    each boundary moved to the nearest pause (within 1.5 s)."""
    total = sum(len(t) for t in texts) or 1
    bounds, cum, last = [], 0, 0.0
    for text in texts[:-1]:
        cum += len(text)
        guess = seconds * cum / total
        near = [g for g in gaps if abs(g - guess) <= 1.5 and g > last + 0.3]
        point = min(near, key=lambda g: abs(g - guess)) if near else guess
        point = max(point, last + 0.3)
        bounds.append(point)
        last = point
    edges = [0.0, *bounds, seconds]
    return [max(edges[i + 1] - edges[i], 0.3) for i in range(len(texts))]


def _retry(call: Any, progress: Any = None, tries: int = 8) -> bytes:
    delay = 8.0
    for attempt in range(tries):
        try:
            return call()
        except providers.ProviderError as exc:
            text = str(exc)
            busy = re.search(r"http_(429|500|502|503|504)", text)
            if not busy or attempt == tries - 1:
                raise
            wait = re.search(r"retry in ([\d.]+)\s*s|retryDelay\D+(\d+)", text, re.I)
            seconds = float(next(g for g in wait.groups() if g)) + 1 if wait else delay
            if progress:
                progress(None, f"rate limit - waiting {int(seconds)} s")
            time.sleep(min(seconds, 90))
            delay = min(delay * 1.8, 90)
        except requests.RequestException:
            if attempt == tries - 1:
                raise
            time.sleep(delay)
    raise providers.ProviderError("provider.http_429")


def group_scenes(scenes: list[dict[str, Any]], limit: int) -> list[list[dict[str, Any]]]:
    groups: list[list[dict[str, Any]]] = []
    for scene in scenes:
        if groups and not scene.get("chapter") and sum(len(s["text"]) for s in groups[-1]) + len(scene["text"]) <= limit:
            groups[-1].append(scene)
        else:
            groups.append([scene])
    return groups


def speak_batched(scenes: list[dict[str, Any]], opts: dict[str, Any], work: Path,
                  progress: Any = None, check: Any = None) -> tuple[Path, float]:
    from . import cloud
    from .video import VideoError, wav_info

    provider = cloud.engine("video_voice")["provider"]
    limit = 1800 if provider == "gemini" else 1000
    style = ("Narrate in a calm, warm, engaging documentary voice" if opts.get("style") == "documentary"
             else "Read in a lively, natural voice")
    groups = group_scenes(scenes, limit)
    pause = 0.45
    chunks: list[bytes] = []
    fmt: tuple[int, int, int] | None = None
    cursor = 0.0
    for index, group in enumerate(groups):
        if check:
            check()

        def report(_fraction: Any, detail: str = "", i: int = index) -> None:
            if progress:
                progress(i / len(groups), detail)

        report(None)
        text = " ".join(s["text"] for s in group)
        wav = _retry(lambda t=text: providers.tts(t, "", opts["voice_rate"], 0, opts["language"], cap="video_voice",
                                                  style=style), report)
        rate, channels, width, frames = wav_info(wav)
        if fmt is None:
            fmt = (rate, channels, width)
        elif fmt != (rate, channels, width):
            raise VideoError("video.voice_format_changed")
        seconds = len(frames) / (rate * channels * width)
        durations = split_timing([s["text"] for s in group], seconds, pauses(frames, rate, channels, width))
        for scene, length in zip(group, durations, strict=True):
            scene["start"], scene["duration"] = round(cursor, 3), round(length, 3)
            cursor += length
        group[-1]["duration"] = round(group[-1]["duration"] + pause, 3)
        cursor += pause
        chunks += [frames, b"\x00" * int(rate * pause) * channels * width]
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
# footage: Wikimedia Commons
# ---------------------------------------------------------------------------

def _plain(value: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", value or ""))).strip()


_commons_cache: dict[str, list[dict[str, Any]]] = {}


def search_commons(query: str, landscape: bool = True) -> list[dict[str, Any]]:
    """Freely licensed photos for ``query`` (commercial use allowed), best first."""
    key = f"{query}|{landscape}"
    if key in _commons_cache:
        return _commons_cache[key]
    params = {"action": "query", "format": "json", "generator": "search", "gsrnamespace": 6,
              "gsrsearch": f"filetype:bitmap {query}", "gsrlimit": 20, "prop": "imageinfo",
              "iiprop": "url|size|mime|extmetadata", "iiurlwidth": 1920}
    response = requests.get(COMMONS_API, params=params, headers=UA, timeout=25)
    response.raise_for_status()
    pages = (response.json().get("query") or {}).get("pages") or {}
    found = []
    for page in sorted(pages.values(), key=lambda p: p.get("index", 0)):
        info = (page.get("imageinfo") or [{}])[0]
        meta = info.get("extmetadata") or {}
        licence = _plain((meta.get("LicenseShortName") or {}).get("value", ""))
        if info.get("mime") not in {"image/jpeg", "image/png"} or not info.get("thumburl"):
            continue
        if not LICENCE_OK.search(licence) or LICENCE_BAD.search(licence):
            continue
        width, height = info.get("width", 0), info.get("height", 0)
        if min(width, height) < 700 or (landscape and width < height * 0.9):
            continue
        artist = _plain((meta.get("Artist") or {}).get("value", ""))[:80] or "Wikimedia Commons"
        found.append({"id": f"wm-{page['pageid']}", "url": info["thumburl"], "source": "wikimedia",
                      "credit": f"{artist} - {licence}", "page": info.get("descriptionurl", ""),
                      "title": page.get("title", "")[5:90]})
    _commons_cache[key] = found
    return found


def _safe_search(query: str, landscape: bool) -> list[dict[str, Any]]:
    try:
        return search_commons(query, landscape)
    except requests.RequestException:
        return []


def scene_queries(subject: str, texts: list[str]) -> list[str]:
    """One short English photo search per scene (asked in batches for small models)."""
    out: list[str] = []
    for start in range(0, len(texts), 15):
        batch = texts[start:start + 15]
        numbered = "\n".join(f"{i + 1}. {t[:200]}" for i, t in enumerate(batch))
        prompt = (f"Documentary subject: {subject}\nNarration lines:\n{numbered}\n\n"
                  "For each line give a 2-4 word English search query for a real photo, painting or map on "
                  "Wikimedia Commons that illustrates it (a concrete place, object, person, animal, event or "
                  f"artwork - nothing abstract). Answer only with a JSON array of exactly {len(batch)} strings.")
        text = llm.complete([{"role": "user", "content": prompt}], cap="video_script", temperature=0.3,
                            max_tokens=60 + 25 * len(batch))
        found = [str(q).strip()[:60] for q in _json_list(text)]
        out += (found + [subject] * len(batch))[:len(batch)]
    return out


def topic_anchor(subject: str) -> str:
    """The place / person / thing the documentary is about, in English, 1-3 words."""
    try:
        text = llm.complete([{"role": "user", "content": f"Documentary subject: {subject}\nWhat is its main place, "
                              "person, thing or event, in English, 1-3 words? Answer with those words only."}],
                            cap="video_script", temperature=0.1, max_tokens=16)
    except Exception:  # noqa: BLE001
        return ""
    words = re.sub(r"[^\w\s'-]", " ", text).split()
    return " ".join(words[:3])


def download_image(item: dict[str, Any], cache: Path) -> Path:
    cache.mkdir(parents=True, exist_ok=True)
    target = cache / (re.sub(r"[^a-z0-9-]", "", item["id"].lower()) + ".jpg")
    if target.is_file() and target.stat().st_size > 5_000:
        return target
    response = requests.get(item["url"], headers=UA, timeout=60)
    response.raise_for_status()
    target.write_bytes(response.content)
    return target


def gather_commons(project: dict[str, Any], todo: list[dict[str, Any]], cache: Path, check: Any,
                   progress: Any = None) -> None:
    opts = project["options"]
    subject = opts["subject"] or opts["script"][:80]
    landscape = opts["aspect"] != "9:16"
    queries = scene_queries(subject, [s["text"] for s in todo])
    anchor = topic_anchor(subject)
    if anchor:  # "wind erosion" alone finds any desert; "wind erosion Cappadocia" stays on topic
        queries = [q if anchor.lower() in q.lower() else f"{q} {anchor}" for q in queries]
    # Commons answers in 2-15 s per search: ask for all of them at once.
    import concurrent.futures

    wanted = list(dict.fromkeys([*queries, subject]))
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        for done, _ in enumerate(pool.map(lambda q: _safe_search(q, landscape), wanted)):
            check()
            if progress:
                progress(0.4 * done / len(wanted), wanted[done])
    used: set[str] = set()
    fallback: list[dict[str, Any]] = []
    for index, (scene, query) in enumerate(zip(todo, queries, strict=False)):
        check()
        if progress:
            progress(0.4 + 0.6 * index / max(len(todo), 1), query)
        pieces = 2 if scene.get("duration", 0) > opts["clip_max"] * 1.8 else 1
        media = []
        plain = query.replace(anchor, "").strip() if anchor else query
        for attempt in dict.fromkeys([query, f"{' '.join(plain.split()[:2])} {anchor}".strip(), anchor or subject,
                                      subject]):
            try:
                results = search_commons(attempt, landscape)
            except requests.RequestException:
                results = []
            if attempt == subject:
                fallback = fallback or results
            for item in results:
                if item["id"] in used:
                    continue
                try:
                    path = download_image(item, cache)
                except requests.RequestException:
                    continue
                used.add(item["id"])
                media.append({"cache": path.name, "url": item["url"], "source": "wikimedia", "kind": "image",
                              "credit": item["credit"], "page": item["page"], "term": attempt})
                if len(media) >= pieces:
                    break
            if media:
                break
        if not media and fallback:  # reuse a subject photo rather than leave a hole
            item = fallback[index % len(fallback)]
            try:
                path = download_image(item, cache)
            except requests.RequestException:
                continue
            media.append({"cache": path.name, "url": item["url"], "source": "wikimedia", "kind": "image",
                          "credit": item["credit"], "page": item["page"], "term": subject})
        if media:
            scene["media"] = media


# ---------------------------------------------------------------------------
# music
# ---------------------------------------------------------------------------

def ambient_music(work: Path, ffmpeg: Any, job_id: str = "") -> Path:
    """A 64-second, seamlessly looping ambient pad (A minor - F - C - G), generated here."""
    chords = [(220.0, 261.63, 329.63), (174.61, 220.0, 261.63), (130.81, 196.0, 261.63), (196.0, 246.94, 293.66)]

    def voice(n: int, detune: float) -> str:
        pick = "+".join(f"eq(floor(mod(t,64)/16),{i})*{c[n] * detune:.3f}" for i, c in enumerate(chords))
        return f"sin(2*PI*({pick})*t)"

    env = "pow(sin(PI*mod(t,16)/16),0.6)"
    left =f"0.10*{env}*({voice(0, 1)}+{voice(1, 1)}+0.8*{voice(2, 1)})"
    right = f"0.10*{env}*({voice(0, 1.003)}+{voice(1, 0.997)}+0.8*{voice(2, 1.002)})"
    out = work / "ambient.wav"
    ffmpeg(["-f", "lavfi", "-i", f"aevalsrc='{left}|{right}':s=48000:d=64",
            "-af", "lowpass=f=1100,aecho=0.8:0.6:180|320:0.35|0.22,volume=1.6", out.name], work, job_id)
    return out


# ---------------------------------------------------------------------------
# YouTube pack
# ---------------------------------------------------------------------------

def _stamp(seconds: float) -> str:
    seconds = int(seconds)
    return f"{seconds // 3600}:{seconds // 60 % 60:02d}:{seconds % 60:02d}" if seconds >= 3600 \
        else f"{seconds // 60}:{seconds % 60:02d}"


def srt(scenes: list[dict[str, Any]]) -> str:
    def t(value: float) -> str:
        ms = int(round(value * 1000))
        return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"

    blocks = []
    for index, scene in enumerate(scenes, 1):
        end = scene["start"] + max(scene["duration"] - 0.3, 0.5)
        blocks.append(f"{index}\n{t(scene['start'])} --> {t(end)}\n{scene['text']}\n")
    return "\n".join(blocks)


def chapters(scenes: list[dict[str, Any]]) -> list[tuple[float, str]]:
    marks = [(float(s["start"]), str(s["chapter"])) for s in scenes if s.get("chapter")]
    if marks:
        marks[0] = (0.0, marks[0][1])
    # YouTube shows chapters only with 3+ entries, the first at 0:00, each at least 10 s long
    clean = [m for i, m in enumerate(marks) if i == 0 or i == len(marks) - 1 or marks[i + 1][0] - m[0] >= 10]
    if len(clean) > 1 and clean[-1][0] - clean[-2][0] < 10:
        clean.pop(-2 if len(clean) > 2 else -1)
    return clean if len(clean) >= 3 else []


def metadata(subject: str, script: str, language: str) -> dict[str, Any]:
    lang = translate.name(language)
    prompt = (f"A YouTube video about: {subject}\nNarration (start):\n{script[:2500]}\n\n"
              f"In {lang}, write: a click-worthy but honest title (max 70 characters), a 2-3 sentence "
              "description, and 12 search tags. Answer only with JSON: "
              '{"title": "...", "description": "...", "tags": ["..."]}')
    text = llm.complete([{"role": "user", "content": prompt}], cap="video_script", temperature=0.6, max_tokens=600)
    match = re.search(r"\{.*\}", text, re.S)
    data: dict[str, Any] = {}
    if match:
        try:
            data = json.loads(match.group(0))
        except ValueError:
            data = {}
    title = str(data.get("title") or subject).strip().strip('"')[:100]
    tags = [str(t).strip().lstrip("#") for t in data.get("tags") or [] if str(t).strip()][:15]
    return {"title": title, "description": str(data.get("description") or "").strip(), "tags": tags}


def description(meta: dict[str, Any], marks: list[tuple[float, str]], credits: list[str]) -> str:
    parts = [meta["title"], "", meta["description"]]
    if marks:
        parts += ["", *[f"{_stamp(s)} {title}" for s, title in marks]]
    if credits:
        parts += ["", "Images / footage:", *[f"- {c}" for c in credits]]
    if meta["tags"]:
        parts += ["", " ".join("#" + re.sub(r"\s+", "", t) for t in meta["tags"][:5])]
    parts += ["", f"Tags: {', '.join(meta['tags'])}"]
    return "\n".join(parts).strip() + "\n"


def best_frame(video: Path, total: float, work: Path, ffmpeg: Any, job_id: str = "") -> float:
    """The most detailed, colourful moment among a few candidates (a bigger JPEG = more detail and colour)."""
    best, best_size = min(total * 0.2, 25.0), 0
    for index, share in enumerate((0.04, 0.12, 0.22, 0.35, 0.5, 0.65)):
        at = total * share
        probe = work / f"cand{index}.jpg"
        try:
            ffmpeg(["-ss", f"{at:.2f}", "-i", video.name, "-frames:v", "1", "-vf", "scale=320:-2", "-q:v", "4",
                    probe.name], work, job_id)
            size = probe.stat().st_size
        except Exception:  # noqa: BLE001
            continue
        if size > best_size:
            best, best_size = at, size
    return best


def upper(text: str, language: str = "") -> str:
    if language[:2] in {"tr", "az"}:  # dotted capital I
        text = text.replace("i", "İ")
    return text.upper()


def thumbnail(video: Path, title: str, at: float, work: Path, font: Path, ffmpeg: Any, job_id: str = "",
              language: str = "") -> Path:
    """1280x720 JPEG: a frame from the video, darkened at the bottom, the title in big letters."""
    from .video import _wrap

    # a thumbnail needs the headline, not the whole title: the part before ':' / ' - ' when there is one
    head = re.split(r"\s*[:|–—]\s*|\s+-\s+", title)[0]
    headline = head if len(head) >= 10 else title
    lines = _wrap(upper(headline, language), 22)
    if len(lines) > 3:
        lines = _wrap(upper(headline, language), 28)[:3]
    (work / "thumb_title.txt").write_bytes("\n".join(lines).encode("utf-8"))  # LF only: CR shows as a gap
    shutil_font = work / ("thumbfont" + font.suffix)
    shutil_font.write_bytes(font.read_bytes())
    size = 92 if len(lines) <= 2 else 78
    vf = ("scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,eq=saturation=1.25:contrast=1.08,"
          + "".join(f"drawbox=x=0:y=ih*{0.30 + i * 0.06:.2f}:w=iw:h=ih:color=black@0.09:t=fill," for i in range(11)) +
          f"drawtext=fontfile={shutil_font.name}:textfile=thumb_title.txt:fontcolor=white:fontsize={size}:"
          "line_spacing=8:borderw=5:bordercolor=black:x=60:y=h-th-60")
    out = work / "youtube-thumbnail.jpg"
    ffmpeg(["-ss", f"{at:.2f}", "-i", video.name, "-frames:v", "1", "-vf", vf, "-q:v", "2", out.name], work, job_id)
    return out


def youtube_pack(project: dict[str, Any], final: Path, total: float, work: Path, ffmpeg: Any, font: Path,
                 credits: list[str], job_id: str = "", clean: Path | None = None) -> dict[str, bytes]:
    """``clean`` is the picture without subtitles - the thumbnail frame comes from it."""
    opts = project["options"]
    script = " ".join(s["text"] for s in project["scenes"])
    try:
        meta = metadata(opts["subject"] or script[:80], script, opts["language"])
    except Exception:  # noqa: BLE001 - the video is done; a plain pack is better than none
        meta = {"title": (opts["subject"] or script[:70]), "description": "", "tags": []}
    files = {"youtube.txt": description(meta, chapters(project["scenes"]), credits).encode("utf-8"),
             "subtitles.srt": srt(project["scenes"]).encode("utf-8")}
    try:
        source = clean if clean and clean.is_file() else final
        thumb = thumbnail(source, meta["title"], best_frame(source, total, work, ffmpeg, job_id), work, font, ffmpeg,
                          job_id, opts["language"])
        files["youtube-thumbnail.jpg"] = thumb.read_bytes()
    except Exception:  # noqa: BLE001
        pass
    return files


def wav_seconds(data: bytes) -> float:
    with wave.open(io.BytesIO(data)) as w:
        return w.getnframes() / w.getframerate()
