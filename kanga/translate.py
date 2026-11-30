"""Translation layer.

Small local models reason noticeably better in English. With the bridge on,
the user's message is translated to the model language, the model answers in
that language, and the answer is translated back - code blocks, inline code,
URLs and Markdown structure are preserved verbatim.
"""

from __future__ import annotations

import re
from functools import lru_cache

from .engines import llm

LANGUAGE_NAMES = {
    "tr": "Turkish", "en": "English", "de": "German", "fr": "French", "es": "Spanish",
    "it": "Italian", "pt": "Portuguese", "ru": "Russian", "ar": "Arabic", "fa": "Persian",
    "ja": "Japanese", "ko": "Korean", "zh": "Chinese (Simplified)", "nl": "Dutch", "pl": "Polish",
    "uk": "Ukrainian", "az": "Azerbaijani", "hi": "Hindi", "id": "Indonesian", "sv": "Swedish",
}
FENCE = re.compile(r"(```.*?```|`[^`\n]+`|https?://\S+)", re.DOTALL)
SYSTEM = ("You are a professional translator. Translate the user's text into {target}. "
          "Keep the meaning, tone, formatting, Markdown, lists, numbers and names exactly. "
          "Placeholders like ⟦0⟧ must be kept unchanged. "
          "Output only the translation - no notes, no quotes, no preface.")


def name(code: str) -> str:
    return LANGUAGE_NAMES.get((code or "").lower()[:2], code or "English")


def looks_like(text: str, code: str) -> bool:
    """Cheap guess used to skip needless round-trips."""
    sample = text[:600]
    if code == "tr":
        return bool(re.search(r"[çğışöüÇĞİŞÖÜ]", sample)) or bool(
            re.search(r"\b(ve|bir|bu|için|ile|ne|nasıl|neden)\b", sample, re.IGNORECASE))
    if code == "en":
        letters = re.findall(r"[A-Za-z]", sample)
        foreign = re.findall(r"[^\x00-\x7F]", sample)
        return len(letters) > 20 and len(foreign) < len(letters) * 0.02
    return False


def _protect(text: str) -> tuple[str, list[str]]:
    kept: list[str] = []

    def keep(match: re.Match) -> str:
        kept.append(match.group(0))
        return f"⟦{len(kept) - 1}⟧"

    return FENCE.sub(keep, text), kept


def _restore(text: str, kept: list[str]) -> str:
    for index, original in enumerate(kept):
        text = text.replace(f"⟦{index}⟧", original)
    return text


@lru_cache(maxsize=512)
def translate(text: str, target: str) -> str:
    text = text.strip()
    if not text:
        return text
    if looks_like(text, target):
        return text
    body, kept = _protect(text)
    if not re.search(r"\w", re.sub(r"⟦\d+⟧", "", body)):
        return text  # nothing but code/links
    out = llm.complete([
        {"role": "system", "content": SYSTEM.format(target=name(target))},
        {"role": "user", "content": body},
    ], temperature=0.1, max_tokens=max(256, len(body)))
    return _restore(out.strip().strip('"'), kept)


BLOCK_RE = re.compile(r"(```.*?```)", re.S)


def translate_blocks(text: str, target: str):
    """Yield the translation block by block (paragraph groups), so the UI can
    show the answer while it is being translated. Code fences pass through
    untouched and in place."""
    for piece in BLOCK_RE.split(text):
        if not piece.strip():
            continue
        if piece.startswith("```"):
            yield piece
            continue
        group = ""
        for para in re.split(r"\n{2,}", piece.strip()):
            if len(group) + len(para) > 1200 and group:
                yield translate(group, target)
                group = ""
            group = f"{group}\n\n{para}" if group else para
        if group:
            yield translate(group, target)


IMAGE_PROMPT = (
    "Rewrite the user's image idea as one vivid English prompt for a text-to-image model. "
    "Describe subject, setting, composition, lighting, style and camera details in a single paragraph "
    "of at most 70 words. Output only the prompt.")


def image_prompt(text: str, enhance: bool) -> str:
    """Translate (and optionally enrich) an image prompt into English."""
    if enhance:
        return llm.complete([{"role": "system", "content": IMAGE_PROMPT},
                             {"role": "user", "content": text}], temperature=0.7, max_tokens=220).strip()
    return translate(text, "en")
