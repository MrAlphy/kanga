"""API keys for optional cloud services, kept apart from the settings file.

Keys live in ``data/keys.json`` and go through :mod:`store`, so they are
encrypted with AES-256-GCM whenever the vault is enabled (and unreadable while
it is locked). They are never sent to the UI: the UI only sees whether a key is
set and its last four characters.
"""

from __future__ import annotations

import threading

from . import paths, settings, store, vault

NAMES = ("openai_key", "image_api_key", "tts_api_key", "stt_api_key", "pexels_key", "pixabay_key")
FILE = paths.DATA_DIR / "keys.json"
_lock = threading.RLock()


def _load() -> dict[str, str]:
    try:
        data = store.read_json(FILE)
    except FileNotFoundError:
        data = {}
    except vault.Locked:
        return {}
    except (OSError, ValueError):
        data = {}
    return {k: str(v) for k, v in (data or {}).items() if k in NAMES and v}


def get(name: str) -> str:
    with _lock:
        return _load().get(name, "")


def set_many(values: dict[str, str]) -> None:
    """Set (non-empty) or clear (empty string) keys. Masked values are ignored."""
    with _lock:
        if vault.enabled() and not vault.unlocked():
            raise vault.Locked
        data = _load()
        for name, value in (values or {}).items():
            if name not in NAMES or value is None or str(value).startswith("••"):
                continue
            value = str(value).strip()
            if value:
                data[name] = value
            else:
                data.pop(name, None)
        store.write_json(FILE, data)


def masked() -> dict[str, str]:
    return {name: ("••••" + value[-4:]) if value else "" for name, value in
            ((n, get(n)) for n in NAMES)}


def migrate_from_settings() -> None:
    """Older builds kept the OpenAI key in settings.json - move it here."""
    import json

    try:
        raw = json.loads(paths.SETTINGS_FILE.read_text("utf-8"))
    except (OSError, ValueError):
        return
    legacy = raw.get("openai_key") if isinstance(raw, dict) else ""
    if legacy:
        try:
            set_many({"openai_key": legacy})
        except vault.Locked:
            return
        raw.pop("openai_key", None)
        settings.save({})  # rewrites settings.json without the legacy key


def reencrypt() -> None:
    """Called after the vault is enabled or disabled so the file follows suit."""
    with _lock:
        if FILE.exists() or store.exists(FILE):
            store.write_json(FILE, _load())
