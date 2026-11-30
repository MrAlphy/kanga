"""Preferences stored on the drive (``data/settings.json``), atomic + thread safe."""

from __future__ import annotations

import json
import os
import tempfile
import threading
from typing import Any

from . import paths

DEFAULTS: dict[str, Any] = {
    "ui_language": "en",             # interface language; English until the user picks another
    "theme": "system",
    "onboarded": False,
    # local choices (each capability can instead use a cloud provider - see "engines")
    "llm_model": "",                 # relative path under models/llm
    "llm_profile": "smart",          # smart (max intelligence + context) | context | speed
    "llm_context_override": 0,       # 0 = optimizer decides
    "llm_context_extend": False,     # allow YaRN context extension beyond the trained length
    # local or cloud, per capability: chat, image, tts, stt, video_script, video_voice, video_image
    "engines": {},
    # translation layer
    "translate_chat": False,
    "translate_image": True,
    "user_language": "en",
    "model_language": "en",
    # image / voice (local choices)
    "image_pack": "",
    "image_recipe": "",
    "image_models": {},
    "tts_voice": "",
    "stt_model": "",
    # video studio: last used options
    "video_defaults": {},
    # privacy
    "vault_auto_lock_minutes": 15,
    "keep_history": True,
}

CHOICES = {
    "llm_profile": {"smart", "context", "speed"},
    "theme": {"system", "dark", "light"},
}

_lock = threading.RLock()
_cache: dict[str, Any] | None = None


def load() -> dict[str, Any]:
    global _cache
    with _lock:
        if _cache is None:
            try:
                raw = json.loads(paths.SETTINGS_FILE.read_text("utf-8"))
            except (OSError, ValueError):
                raw = {}
            raw = raw if isinstance(raw, dict) else {}
            if raw.get("llm_backend") == "openai" and not raw.get("engines"):  # 0.9 / 1.0 settings
                raw["engines"] = {"chat": {"mode": "api", "provider": "custom", "url": raw.get("openai_url", ""),
                                           "model": raw.get("remote_model", "")}}
            _cache = {**DEFAULTS, **{k: v for k, v in raw.items() if k in DEFAULTS and _valid(k, v)}}
        return dict(_cache)


def _valid(key: str, value: Any) -> bool:
    if key in CHOICES:
        return value in CHOICES[key]
    default = DEFAULTS[key]
    if isinstance(default, bool):
        return isinstance(value, bool)
    if isinstance(default, (int, float)):
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if isinstance(default, str):
        return isinstance(value, str) and len(value) < 4096
    return isinstance(value, type(default))


def save(changes: dict[str, Any]) -> dict[str, Any]:
    global _cache
    with _lock:
        current = load()
        for key, value in (changes or {}).items():
            if key == "engines" and isinstance(value, dict):
                from .cloud import clean_engines

                merged = dict(current.get("engines") or {})
                for cap, entry in value.items():
                    if isinstance(entry, dict):
                        merged[cap] = {**(merged.get(cap) or {}), **entry}
                current["engines"] = clean_engines(merged)
            elif key in DEFAULTS and _valid(key, value):
                current[key] = value
        paths.SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".settings-", dir=paths.SETTINGS_FILE.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(current, handle, ensure_ascii=False, indent=2)
            os.replace(tmp, paths.SETTINGS_FILE)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)
        _cache = current
        return dict(current)


def public() -> dict[str, Any]:
    """Settings for the UI (engines fully resolved). API keys are not settings - see :mod:`keys`."""
    from .cloud import clean_engines

    data = load()
    data["engines"] = clean_engines(data.get("engines"))
    return data


def reset_cache() -> None:
    global _cache
    with _lock:
        _cache = None
