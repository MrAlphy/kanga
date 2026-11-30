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
    # chat brain: a model on the drive, or any OpenAI-compatible API
    "llm_backend": "local",          # local | openai (= any OpenAI-compatible endpoint)
    "llm_model": "",                 # relative path under models/llm for local
    "llm_profile": "smart",          # smart (max intelligence + context) | context | speed
    "llm_context_override": 0,       # 0 = optimizer decides
    "llm_context_extend": False,     # allow YaRN context extension beyond the trained length
    "openai_url": "https://api.openai.com/v1",
    "remote_model": "",
    # translation layer
    "translate_chat": False,
    "translate_image": True,
    "user_language": "en",
    "model_language": "en",
    # image
    "image_engine": "local",         # local | api (OpenAI-compatible images endpoint)
    "image_pack": "",
    "image_api_url": "https://api.openai.com/v1",
    "image_api_model": "gpt-image-1",
    "image_recipe": "",
    "image_models": {},
    # voice
    "tts_engine": "local",           # local | openai | elevenlabs
    "tts_voice": "",
    "tts_api_url": "https://api.openai.com/v1",
    "tts_api_model": "",
    "tts_api_voice": "",
    "stt_engine": "local",           # local | api
    "stt_model": "",
    "stt_api_url": "https://api.openai.com/v1",
    "stt_api_model": "whisper-1",
    # video studio: last used options
    "video_defaults": {},
    # privacy
    "vault_auto_lock_minutes": 15,
    "keep_history": True,
}

CHOICES = {
    "llm_backend": {"local", "openai"},
    "llm_profile": {"smart", "context", "speed"},
    "image_engine": {"local", "api"},
    "tts_engine": {"local", "openai", "elevenlabs"},
    "stt_engine": {"local", "api"},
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
            if raw.get("llm_backend") in {"ollama", "lmstudio"}:  # removed backends
                raw["llm_backend"] = "local"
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
            if key in DEFAULTS and _valid(key, value):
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
    """Settings for the UI. API keys are not settings - see :mod:`keys`."""
    return load()


def reset_cache() -> None:
    global _cache
    with _lock:
        _cache = None
