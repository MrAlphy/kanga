"""Preferences stored on the drive (``data/settings.json``), atomic + thread safe."""

from __future__ import annotations

import json
import os
import tempfile
import threading
from typing import Any

from . import paths

DEFAULTS: dict[str, Any] = {
    "ui_language": "",               # "" = follow the browser
    "theme": "system",
    "onboarded": False,
    # chat brain
    "llm_backend": "local",          # local | ollama | lmstudio | openai
    "llm_model": "",                 # relative path under models/llm for local
    "llm_profile": "smart",          # smart (max intelligence + context) | context | speed
    "llm_context_override": 0,       # 0 = optimizer decides
    "ollama_url": "http://127.0.0.1:11434/v1",
    "lmstudio_url": "http://127.0.0.1:1234/v1",
    "openai_url": "https://api.openai.com/v1",
    "openai_key": "",
    "remote_model": "",
    # translation layer
    "translate_chat": False,
    "translate_image": True,
    "user_language": "tr",
    "model_language": "en",
    # image
    "image_recipe": "",
    "image_models": {},
    # voice
    "tts_voice": "",
    "stt_model": "",
    # privacy
    "vault_auto_lock_minutes": 15,
    "keep_history": True,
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
            _cache = {**DEFAULTS, **{k: v for k, v in (raw or {}).items() if k in DEFAULTS}}
        return dict(_cache)


def save(changes: dict[str, Any]) -> dict[str, Any]:
    global _cache
    with _lock:
        current = load()
        for key, value in (changes or {}).items():
            if key in DEFAULTS:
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
    """Settings safe to send to the UI (secrets masked)."""
    data = load()
    if data.get("openai_key"):
        data["openai_key"] = "••••" + str(data["openai_key"])[-4:]
    return data


def reset_cache() -> None:
    global _cache
    with _lock:
        _cache = None
