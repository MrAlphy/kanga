"""On-drive storage for chats, gallery items and documents.

Files are written encrypted (``*.kenc``) whenever the vault is enabled, and
read transparently while it is unlocked. Items whose metadata is encrypted are
reported as ``locked`` instead of failing the whole listing.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from . import paths, vault

ENC = ".kenc"
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{5,40}$")


def new_id(prefix: str = "") -> str:
    stamp = time.strftime("%Y%m%d-%H%M%S")
    return f"{prefix}{stamp}-{uuid.uuid4().hex[:6]}"


def valid_id(item_id: str) -> bool:
    return bool(ID_RE.match(item_id or ""))


def write(path: Path, data: bytes) -> Path:
    """Write ``data`` to ``path`` (encrypted as ``path.kenc`` when the vault is on)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if vault.enabled():
        target = path.with_name(path.name + ENC)
        payload = vault.encrypt(data)
        stale = path
    else:
        target, payload, stale = path, data, path.with_name(path.name + ENC)
    tmp = target.with_name(target.name + ".tmp")
    tmp.write_bytes(payload)
    os.replace(tmp, target)
    if stale.exists():
        stale.unlink()
    return target


def exists(path: Path) -> bool:
    return path.exists() or path.with_name(path.name + ENC).exists()


def read(path: Path) -> bytes:
    enc = path.with_name(path.name + ENC)
    if enc.exists():
        return vault.decrypt(enc.read_bytes())
    return path.read_bytes()


def write_json(path: Path, data: Any) -> Path:
    return write(path, json.dumps(data, ensure_ascii=False, indent=1).encode("utf-8"))


def read_json(path: Path) -> Any:
    return json.loads(read(path).decode("utf-8"))


USER_FILES = ("keys.json", "drafts.json")  # single files under data/ that hold user data


# ---------------------------------------------------------------------------
# drafts: what is typed and chosen on each page, saved as you go
# ---------------------------------------------------------------------------

DRAFT_PAGES = {"video", "image", "write", "voice", "translate", "chat"}
DRAFT_LIMIT = 400_000  # bytes per page


_drafts_lock = threading.Lock()


def load_drafts() -> dict[str, Any]:
    path = paths.DATA_DIR / "drafts.json"
    if not exists(path):
        return {}
    try:
        data = read_json(path)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def get_draft(page: str) -> Any:
    return load_drafts().get(page) if page in DRAFT_PAGES else None


def save_draft(page: str, value: Any) -> bool:
    if page not in DRAFT_PAGES or len(json.dumps(value, ensure_ascii=False)) > DRAFT_LIMIT:
        return False
    with _drafts_lock:
        drafts = load_drafts()
        if value is None:
            drafts.pop(page, None)
        else:
            drafts[page] = value
        write_json(paths.DATA_DIR / "drafts.json", drafts)
    return True


def encrypt_everything() -> int:
    """Encrypt every plain file under data/ that belongs to the user."""
    count = 0
    for name in USER_FILES:
        plain = paths.DATA_DIR / name
        if plain.is_file():
            write(plain, plain.read_bytes())
            count += 1
    for root in (paths.CHATS_DIR, paths.GALLERY_DIR, paths.DOCS_DIR):
        for file in list(root.rglob("*")):
            if file.is_file() and not file.name.endswith((ENC, ".tmp")):
                write(file, file.read_bytes())
                count += 1
    return count


def decrypt_everything() -> int:
    count = 0
    for name in USER_FILES:
        enc = paths.DATA_DIR / (name + ENC)
        if enc.is_file():
            (paths.DATA_DIR / name).write_bytes(vault.decrypt(enc.read_bytes()))
            enc.unlink()
            count += 1
    for root in (paths.CHATS_DIR, paths.GALLERY_DIR, paths.DOCS_DIR):
        for file in list(root.rglob(f"*{ENC}")):
            plain = file.with_name(file.name[: -len(ENC)])
            plain.write_bytes(vault.decrypt(file.read_bytes()))
            file.unlink()
            count += 1
    return count


# ---------------------------------------------------------------------------
# chats
# ---------------------------------------------------------------------------

def chat_path(chat_id: str) -> Path:
    if not valid_id(chat_id):
        raise ValueError("bad id")
    return paths.CHATS_DIR / f"{chat_id}.json"


def list_chats() -> list[dict[str, Any]]:
    out = []
    for file in paths.CHATS_DIR.glob("*.json*"):
        if file.name.endswith(".tmp"):
            continue
        chat_id = file.name.split(".json")[0]
        try:
            data = read_json(paths.CHATS_DIR / f"{chat_id}.json")
            out.append({"id": chat_id, "title": data.get("title", ""), "updated": data.get("updated", 0),
                        "messages": len(data.get("messages", [])), "pinned": data.get("pinned", False),
                        "persona": data.get("persona", "")})
        except vault.Locked:
            out.append({"id": chat_id, "locked": True, "updated": file.stat().st_mtime})
        except (OSError, ValueError):
            continue
    out.sort(key=lambda c: (not c.get("pinned"), -c.get("updated", 0)))
    return out


def load_chat(chat_id: str) -> dict[str, Any]:
    return read_json(chat_path(chat_id))


def save_chat(chat: dict[str, Any]) -> dict[str, Any]:
    chat["updated"] = time.time()
    write_json(chat_path(chat["id"]), chat)
    return chat


def delete_chat(chat_id: str) -> None:
    path = chat_path(chat_id)
    for candidate in (path, path.with_name(path.name + ENC)):
        candidate.unlink(missing_ok=True)


# ---------------------------------------------------------------------------
# gallery (images, audio, documents, transcripts...)
# ---------------------------------------------------------------------------

def item_dir(item_id: str) -> Path:
    if not valid_id(item_id):
        raise ValueError("bad id")
    return paths.GALLERY_DIR / item_id


def add_item(kind: str, files: dict[str, bytes], meta: dict[str, Any]) -> dict[str, Any]:
    item_id = new_id()
    folder = item_dir(item_id)
    for name, data in files.items():
        write(folder / os.path.basename(name), data)
    record = {"id": item_id, "kind": kind, "created": time.time(), "files": list(files),
              "favorite": False, **meta}
    write_json(folder / "meta.json", record)
    return record


def list_items(kind: str = "", query: str = "", favorites: bool = False) -> list[dict[str, Any]]:
    out = []
    if not paths.GALLERY_DIR.is_dir():
        return out
    for folder in paths.GALLERY_DIR.iterdir():
        if not folder.is_dir():
            continue
        try:
            meta = read_json(folder / "meta.json")
        except vault.Locked:
            out.append({"id": folder.name, "locked": True, "created": folder.stat().st_mtime})
            continue
        except (OSError, ValueError):
            continue
        if kind and meta.get("kind") != kind:
            continue
        if favorites and not meta.get("favorite"):
            continue
        if query and query.lower() not in json.dumps(meta, ensure_ascii=False).lower():
            continue
        out.append(meta)
    out.sort(key=lambda m: m.get("created", 0), reverse=True)
    return out


def get_item(item_id: str) -> dict[str, Any]:
    return read_json(item_dir(item_id) / "meta.json")


def update_item(item_id: str, changes: dict[str, Any]) -> dict[str, Any]:
    meta = get_item(item_id)
    meta.update({k: v for k, v in changes.items() if k in {"favorite", "title", "tags", "note"}})
    write_json(item_dir(item_id) / "meta.json", meta)
    return meta


def item_file(item_id: str, name: str) -> bytes:
    meta = get_item(item_id)
    if name not in meta.get("files", []):
        raise FileNotFoundError(name)
    return read(item_dir(item_id) / os.path.basename(name))


def delete_item(item_id: str) -> None:
    shutil.rmtree(item_dir(item_id), ignore_errors=True)


def storage_usage() -> dict[str, int]:
    def size(root: Path) -> int:
        return sum(f.stat().st_size for f in root.rglob("*") if f.is_file()) if root.is_dir() else 0

    return {"models_llm": size(paths.LLM_DIR), "models_image": size(paths.IMAGE_DIR),
            "models_voice": size(paths.VOICE_DIR) + size(paths.STT_DIR),
            "gallery": size(paths.GALLERY_DIR), "chats": size(paths.CHATS_DIR), "docs": size(paths.DOCS_DIR)}
