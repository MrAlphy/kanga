"""Drive tools: where Kanga runs from, how fast it is, and cloning Kanga onto
another USB drive (the "USB maker")."""

from __future__ import annotations

import ctypes
import os
import shutil
import string
import sys
import threading
import time
from pathlib import Path
from typing import Any

from . import paths

FAT32_LIMIT = 4 * 1024 ** 3 - 1
DRIVE_TYPES = {2: "removable", 3: "fixed", 4: "network", 5: "cdrom", 6: "ramdisk"}
_clone: dict[str, Any] = {"running": False}


def volume(path: Path) -> dict[str, Any]:
    anchor = Path(path).resolve().anchor or str(path)
    usage = shutil.disk_usage(anchor)
    info = {"root": anchor, "total": usage.total, "free": usage.free, "filesystem": "", "label": "",
            "type": "fixed"}
    if sys.platform == "win32":
        name_buf = ctypes.create_unicode_buffer(261)
        fs_buf = ctypes.create_unicode_buffer(261)
        ok = ctypes.windll.kernel32.GetVolumeInformationW(ctypes.c_wchar_p(anchor), name_buf, 261, None,
                                                          None, None, fs_buf, 261)
        if ok:
            info["label"], info["filesystem"] = name_buf.value, fs_buf.value
        info["type"] = DRIVE_TYPES.get(ctypes.windll.kernel32.GetDriveTypeW(ctypes.c_wchar_p(anchor)), "fixed")
    return info


def here() -> dict[str, Any]:
    info = volume(paths.ROOT)
    info["kanga_root"] = str(paths.ROOT)
    info["portable"] = info["type"] == "removable"
    info["fat32_warning"] = info["filesystem"].upper() == "FAT32"
    return info


def drives() -> list[dict[str, Any]]:
    out = []
    if sys.platform == "win32":
        mask = ctypes.windll.kernel32.GetLogicalDrives()
        for index, letter in enumerate(string.ascii_uppercase):
            if mask & (1 << index):
                root = f"{letter}:\\"
                try:
                    info = volume(Path(root))
                except OSError:
                    continue
                info["has_kanga"] = (Path(root) / "Kanga" / "Kanga.exe").exists() or (Path(root) / "Kanga.exe").exists()
                info["is_current"] = Path(root).resolve() == Path(paths.ROOT.anchor).resolve()
                out.append(info)
    else:
        for base in (Path("/media"), Path("/run/media"), Path("/Volumes")):
            if base.is_dir():
                for mount in base.rglob("*"):
                    if mount.is_dir() and os.path.ismount(mount):
                        out.append(volume(mount))
    return out


def speed_test(size_mb: int = 256) -> dict[str, Any]:
    paths.TMP_DIR.mkdir(parents=True, exist_ok=True)
    target = paths.TMP_DIR / "speedtest.bin"
    block = os.urandom(4 * 1024 * 1024)
    blocks = max(1, size_mb // 4)
    started = time.perf_counter()
    with open(target, "wb", buffering=0) as out:
        out.writelines(block for _ in range(blocks))
        os.fsync(out.fileno())
    write_s = time.perf_counter() - started
    started = time.perf_counter()
    with open(target, "rb", buffering=0) as source:
        while source.read(4 * 1024 * 1024):
            pass
    read_s = time.perf_counter() - started
    target.unlink(missing_ok=True)
    mb = blocks * 4
    write_mb, read_mb = round(mb / write_s, 1), round(mb / read_s, 1)
    verdict = "fast" if read_mb >= 150 else "ok" if read_mb >= 60 else "slow"
    return {"write_mb_s": write_mb, "read_mb_s": read_mb, "verdict": verdict,
            "note": "Reads may be cached by the OS; real model loads can be slower."}


def clone_status() -> dict[str, Any]:
    return dict(_clone)


def clone(target_root: str, include_models: list[str], include_data: bool = False) -> dict[str, Any]:
    """Copy Kanga (app + launcher + chosen models) to ``<target_root>/Kanga``."""
    if _clone.get("running"):
        return {"ok": False, "error": "usb.clone_running"}
    target = Path(target_root) / "Kanga"
    if Path(target_root).resolve() == Path(paths.ROOT.anchor).resolve() or paths.within(paths.ROOT, target):
        return {"ok": False, "error": "usb.same_drive"}
    plan: list[tuple[Path, Path]] = []
    for item in ("Kanga.exe", "Kanga.cmd", "README.txt", "LICENSE.txt"):
        if (paths.ROOT / item).is_file():
            plan.append((paths.ROOT / item, target / item))
    for file in (paths.ROOT / "app").rglob("*"):
        if file.is_file() and "__pycache__" not in file.parts:
            plan.append((file, target / file.relative_to(paths.ROOT)))
    for rel in include_models:
        source = (paths.MODELS_DIR / rel).resolve()
        if not paths.within(paths.MODELS_DIR, source):
            continue
        files = [source] if source.is_file() else [f for f in source.rglob("*") if f.is_file()]
        plan += [(f, target / f.relative_to(paths.ROOT)) for f in files]
    if include_data:
        plan += [(f, target / f.relative_to(paths.ROOT)) for f in paths.DATA_DIR.rglob("*")
                 if f.is_file() and "tmp" not in f.relative_to(paths.DATA_DIR).parts[:1]]
    total = sum(src.stat().st_size for src, _ in plan)
    info = volume(Path(target_root))
    if total > info["free"]:
        return {"ok": False, "error": "usb.no_space", "need": total, "free": info["free"]}
    if info["filesystem"].upper() == "FAT32" and any(src.stat().st_size > FAT32_LIMIT for src, _ in plan):
        return {"ok": False, "error": "usb.fat32"}

    def worker() -> None:
        done = 0
        try:
            for src, dst in plan:
                dst.parent.mkdir(parents=True, exist_ok=True)
                with open(src, "rb") as fin, open(dst, "wb") as fout:
                    while chunk := fin.read(8 * 1024 * 1024):
                        fout.write(chunk)
                        done += len(chunk)
                        _clone.update(copied=done, percent=round(done * 100 / max(total, 1), 1),
                                      current=src.name)
            _clone.update(running=False, status="done", finished=time.time())
        except OSError as exc:
            _clone.update(running=False, status="error", error=str(exc)[:200])

    _clone.clear()
    _clone.update(running=True, status="running", total=total, copied=0, percent=0.0, target=str(target),
                  files=len(plan), started=time.time())
    threading.Thread(target=worker, daemon=True).start()
    return {"ok": True, **clone_status()}
