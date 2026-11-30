"""Encrypted vault for everything Kanga stores on the drive.

* A random 256-bit **data key** encrypts files with AES-256-GCM.
* The data key is stored only *wrapped* (AES-GCM) under a key derived from the
  password with scrypt (N=2^15, r=8, p=1), so changing the password re-wraps
  one key instead of re-encrypting every file.
* Unlocking keeps the data key in memory only; locking (manually, on
  inactivity or on exit) wipes it. Losing the password means losing the data -
  there is deliberately no recovery backdoor.

File format: ``b"KNG1" | 12-byte nonce | ciphertext+tag``.
"""

from __future__ import annotations

import base64
import json
import os
import secrets
import threading
import time
from typing import Any

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

from . import paths, settings

MAGIC = b"KNG1"
SCRYPT = {"n": 2 ** 15, "r": 8, "p": 1}

_lock = threading.RLock()
_key: bytes | None = None
_last_used = 0.0


class Locked(Exception):
    """Raised when encrypted data is accessed while the vault is locked."""


class BadPassword(Exception):
    pass


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


def _unb64(text: str) -> bytes:
    return base64.b64decode(text)


def _derive(password: str, salt: bytes, params: dict[str, int]) -> bytes:
    return Scrypt(salt=salt, length=32, n=params["n"], r=params["r"], p=params["p"]).derive(
        password.encode("utf-8"))


def _config() -> dict[str, Any] | None:
    try:
        return json.loads(paths.VAULT_FILE.read_text("utf-8"))
    except (OSError, ValueError):
        return None


def enabled() -> bool:
    return _config() is not None


def unlocked() -> bool:
    _maybe_auto_lock()
    return _key is not None


def status() -> dict[str, Any]:
    return {"enabled": enabled(), "unlocked": unlocked(),
            "auto_lock_minutes": settings.load()["vault_auto_lock_minutes"]}


def _write_config(password: str, data_key: bytes) -> None:
    salt = secrets.token_bytes(16)
    kek = _derive(password, salt, SCRYPT)
    nonce = secrets.token_bytes(12)
    wrapped = AESGCM(kek).encrypt(nonce, data_key, b"kanga-vault")
    config = {"version": 1, "kdf": "scrypt", **SCRYPT, "salt": _b64(salt), "nonce": _b64(nonce),
              "wrapped_key": _b64(wrapped), "created": time.time()}
    paths.VAULT_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = paths.VAULT_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(config, indent=2), "utf-8")
    os.replace(tmp, paths.VAULT_FILE)


def setup(password: str) -> None:
    global _key, _last_used
    if len(password) < 8:
        raise ValueError("vault.password_too_short")
    with _lock:
        if enabled():
            raise ValueError("vault.already_enabled")
        data_key = secrets.token_bytes(32)
        _write_config(password, data_key)
        _key, _last_used = data_key, time.time()


def unlock(password: str) -> None:
    global _key, _last_used
    config = _config()
    if config is None:
        raise ValueError("vault.not_enabled")
    kek = _derive(password, _unb64(config["salt"]), {k: config[k] for k in ("n", "r", "p")})
    try:
        data_key = AESGCM(kek).decrypt(_unb64(config["nonce"]), _unb64(config["wrapped_key"]),
                                       b"kanga-vault")
    except InvalidTag as exc:
        raise BadPassword from exc
    with _lock:
        _key, _last_used = data_key, time.time()


def lock() -> None:
    global _key
    with _lock:
        _key = None


def change_password(old: str, new: str) -> None:
    if len(new) < 8:
        raise ValueError("vault.password_too_short")
    unlock(old)
    with _lock:
        assert _key is not None
        _write_config(new, _key)


def _maybe_auto_lock() -> None:
    minutes = settings.load()["vault_auto_lock_minutes"]
    if _key is not None and minutes and time.time() - _last_used > minutes * 60:
        lock()


def touch() -> None:
    global _last_used
    _last_used = time.time()


def _data_key() -> bytes:
    _maybe_auto_lock()
    if _key is None:
        raise Locked
    touch()
    return _key


def encrypt(data: bytes) -> bytes:
    nonce = secrets.token_bytes(12)
    return MAGIC + nonce + AESGCM(_data_key()).encrypt(nonce, data, MAGIC)


def decrypt(blob: bytes) -> bytes:
    if not blob.startswith(MAGIC):
        return blob
    return AESGCM(_data_key()).decrypt(blob[4:16], blob[16:], MAGIC)


def is_encrypted(blob: bytes) -> bool:
    return blob[:4] == MAGIC
