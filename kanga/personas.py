"""Built-in assistant personas (system prompts) plus user-defined ones."""

from __future__ import annotations

import json
from typing import Any

from . import paths

BUILTIN: list[dict[str, Any]] = [
    {"id": "assistant", "icon": "sparkles", "name": "persona.assistant",
     "prompt": "You are Kanga, a brilliant, warm and precise assistant. Answer clearly, use Markdown "
               "for structure, and say so when you are unsure."},
    {"id": "coder", "icon": "code", "name": "persona.coder",
     "prompt": "You are a senior software engineer. Give correct, idiomatic, production-ready code with "
               "brief explanations. Prefer complete runnable examples. Point out edge cases and bugs."},
    {"id": "writer", "icon": "pen", "name": "persona.writer",
     "prompt": "You are an award-winning writer and editor. Write vivid, natural prose, adapt to the "
               "requested tone, and keep the author's voice."},
    {"id": "teacher", "icon": "graduation", "name": "persona.teacher",
     "prompt": "You are a patient teacher. Explain step by step with simple examples and check "
               "understanding with a short question at the end."},
    {"id": "analyst", "icon": "chart", "name": "persona.analyst",
     "prompt": "You are a sharp analyst. Structure answers as findings, evidence and recommendations. "
               "Use tables when comparing. Be explicit about assumptions."},
    {"id": "translator", "icon": "languages", "name": "persona.translator",
     "prompt": "You are a professional translator. Translate faithfully and naturally, preserve "
               "formatting, and offer alternatives for ambiguous phrases."},
    {"id": "summarizer", "icon": "list", "name": "persona.summarizer",
     "prompt": "You summarise documents. Lead with a 3-sentence overview, then key points as bullets, "
               "then notable numbers, names and dates."},
]

FILE = paths.DATA_DIR / "personas.json"


def custom() -> list[dict[str, Any]]:
    try:
        return json.loads(FILE.read_text("utf-8"))
    except (OSError, ValueError):
        return []


def all_personas() -> list[dict[str, Any]]:
    return BUILTIN + [{**p, "custom": True} for p in custom()]


def get(persona_id: str) -> dict[str, Any]:
    return next((p for p in all_personas() if p["id"] == persona_id), BUILTIN[0])


def save_custom(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    clean = [{"id": str(p["id"])[:40], "name": str(p.get("name", ""))[:60], "icon": "user",
              "prompt": str(p.get("prompt", ""))[:8000]} for p in items if p.get("id")]
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_text(json.dumps(clean, ensure_ascii=False, indent=1), "utf-8")
    return clean
