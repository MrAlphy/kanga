"""Portable filesystem layout.

Everything Kanga reads or writes lives under one root folder - typically the
root of a USB drive - so the host computer is left untouched::

    <ROOT>/
      Kanga.exe              launcher
      app/                   runtime, code, UI and engines (read-mostly)
        runtime/             embedded CPython
        kanga/  web/  bin/llama/  bin/sd/
      models/
        llm/                 GGUF chat models
        image/               stable-diffusion.cpp model dirs (diffusion_models, vae, ...)
        voice/               TTS voices (sherpa-onnx)
        stt/                 speech recognition models
      data/
        settings.json  hosts/  chats/  gallery/  docs/  vault.json  logs/  tmp/  webview/

``ROOT`` is ``$KANGA_ROOT`` when set (the launcher sets it), otherwise the
folder above ``app/`` in a packaged build, or ``<repo>/.portable`` in a
development checkout.
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent


def _root() -> Path:
    override = os.environ.get("KANGA_ROOT", "").strip()
    if override:
        if len(override) == 2 and override[1] == ":":
            override += os.sep  # "D:" means "current folder on D:", we want the drive root
        return Path(override).expanduser().resolve()
    # packaged: <ROOT>/app/kanga/paths.py
    if PACKAGE_DIR.parent.name == "app" and (PACKAGE_DIR.parent / "runtime").is_dir():
        return PACKAGE_DIR.parent.parent
    return PACKAGE_DIR.parent / ".portable"


ROOT = _root()
APP_DIR = ROOT / "app" if (ROOT / "app" / "kanga").is_dir() else PACKAGE_DIR.parent
WEB_DIR = APP_DIR / "web" / "dist" if (APP_DIR / "web" / "dist").is_dir() else APP_DIR / "web"
BIN_DIR = ROOT / "app" / "bin"
LLAMA_DIR = BIN_DIR / "llama"
SD_DIR = BIN_DIR / "sd"

MODELS_DIR = ROOT / "models"
LLM_DIR = MODELS_DIR / "llm"
IMAGE_DIR = MODELS_DIR / "image"
VOICE_DIR = MODELS_DIR / "voice"
STT_DIR = MODELS_DIR / "stt"

DATA_DIR = ROOT / "data"
SETTINGS_FILE = DATA_DIR / "settings.json"
HOSTS_DIR = DATA_DIR / "hosts"
CHATS_DIR = DATA_DIR / "chats"
GALLERY_DIR = DATA_DIR / "gallery"
DOCS_DIR = DATA_DIR / "docs"
VAULT_FILE = DATA_DIR / "vault.json"
LOGS_DIR = DATA_DIR / "logs"
TMP_DIR = DATA_DIR / "tmp"
WEBVIEW_DIR = DATA_DIR / "webview"
DOWNLOADS_DIR = DATA_DIR / "downloads"
DOWNLOADS_STATE = DATA_DIR / "downloads.json"

IMAGE_CATEGORIES = ("diffusion_models", "checkpoints", "text_encoders", "vae", "loras",
                    "upscale_models", "recipes")


def ensure() -> None:
    for directory in (LLM_DIR, VOICE_DIR, STT_DIR, HOSTS_DIR, CHATS_DIR, GALLERY_DIR, DOCS_DIR,
                      LOGS_DIR, TMP_DIR, WEBVIEW_DIR, DOWNLOADS_DIR, LLAMA_DIR, SD_DIR):
        directory.mkdir(parents=True, exist_ok=True)
    for category in IMAGE_CATEGORIES:
        (IMAGE_DIR / category).mkdir(parents=True, exist_ok=True)


def confine_to_root() -> None:
    """Keep temp files and library caches on the drive, not on the host."""
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    tempfile.tempdir = str(TMP_DIR)
    for key in ("TMP", "TEMP", "TMPDIR"):
        os.environ[key] = str(TMP_DIR)
    os.environ.setdefault("HF_HOME", str(DATA_DIR / "cache" / "hf"))
    os.environ.setdefault("PYTHONPYCACHEPREFIX", str(DATA_DIR / "cache" / "pyc"))
    os.environ["WEBVIEW2_USER_DATA_FOLDER"] = str(WEBVIEW_DIR)
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(BIN_DIR / "browser")


def within(base: Path, candidate: Path) -> bool:
    try:
        candidate.resolve().relative_to(base.resolve())
        return True
    except (ValueError, OSError):
        return False


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))
