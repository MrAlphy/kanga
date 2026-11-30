"""Hardware discovery: RAM, GPUs and VRAM.

Probing GPUs spawns processes (``nvidia-smi`` / PowerShell), which is slow, so
results are computed once in the background and cached. API handlers only ever
read the cache and never block on a probe.
"""

from __future__ import annotations

import glob
import os
import platform
import shutil
import subprocess
import sys
import threading
import time
from dataclasses import asdict, dataclass, field

_NO_WINDOW = 0x08000000 if os.name == "nt" else 0


@dataclass
class GPU:
    name: str
    vendor: str
    vram_gb: float = 0.0
    free_vram_gb: float = 0.0


@dataclass
class Hardware:
    ram_total_gb: float = 0.0
    ram_free_gb: float = 0.0
    cpu: str = ""
    cpu_threads: int = 0
    platform: str = ""
    gpus: list[GPU] = field(default_factory=list)
    probed_at: float = 0.0

    @property
    def best_gpu(self) -> GPU | None:
        dedicated = [g for g in self.gpus if g.vram_gb > 0]
        return max(dedicated, key=lambda g: g.vram_gb) if dedicated else None

    def to_dict(self) -> dict:
        data = asdict(self)
        best = self.best_gpu
        data["best_gpu"] = asdict(best) if best else None
        return data


def _vendor(name: str) -> str:
    lowered = name.lower()
    for key, vendor in (("nvidia", "nvidia"), ("geforce", "nvidia"), ("rtx", "nvidia"),
                        ("radeon", "amd"), ("amd", "amd"), ("intel", "intel"),
                        ("apple", "apple")):
        if key in lowered:
            return vendor
    return "other"


def memory() -> tuple[float, float]:
    """(total_gb, free_gb) without third-party packages."""
    try:
        if os.name == "nt":
            import ctypes

            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            stat = MEMORYSTATUSEX()
            stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
                return stat.ullTotalPhys / 1024 ** 3, stat.ullAvailPhys / 1024 ** 3
        elif sys.platform == "darwin":
            return _mac_memory()
        elif os.path.exists("/proc/meminfo"):
            info = {}
            with open("/proc/meminfo", encoding="ascii") as handle:
                for line in handle:
                    key, _, value = line.partition(":")
                    info[key] = int(value.split()[0]) * 1024  # kB
            free = info.get("MemAvailable", info.get("MemFree", 0))
            return info.get("MemTotal", 0) / 1024 ** 3, free / 1024 ** 3
        elif hasattr(os, "sysconf"):
            page = os.sysconf("SC_PAGE_SIZE")
            total = os.sysconf("SC_PHYS_PAGES") * page
            free = os.sysconf("SC_AVPHYS_PAGES") * page
            return total / 1024 ** 3, free / 1024 ** 3
    except Exception:  # noqa: BLE001
        pass
    return 0.0, 0.0


def _mac_memory() -> tuple[float, float]:
    """macOS: total from sysctl, available = free + inactive + speculative pages (vm_stat)."""
    total = int(_run(["sysctl", "-n", "hw.memsize"]).strip() or 0)
    stats = _run(["vm_stat"])
    page = 16384 if platform.machine() == "arm64" else 4096
    first = stats.splitlines()[0] if stats else ""
    if "page size of" in first:
        page = int(first.split("page size of")[1].split()[0])
    pages = 0
    for line in stats.splitlines():
        if line.startswith(("Pages free", "Pages inactive", "Pages speculative")):
            pages += int(line.split(":")[1].strip().rstrip("."))
    return total / 1024 ** 3, pages * page / 1024 ** 3


def _linux_gpus() -> list[GPU]:
    """AMD / Intel / NVIDIA cards from sysfs; AMD reports its VRAM there (NVIDIA comes from nvidia-smi)."""
    gpus = []
    for card in sorted(glob.glob("/sys/class/drm/card[0-9]")):
        device = os.path.join(card, "device")
        try:
            with open(os.path.join(device, "vendor"), encoding="ascii") as handle:
                vendor_id = handle.read().strip()
        except OSError:
            continue
        vendor = {"0x1002": "amd", "0x10de": "nvidia", "0x8086": "intel"}.get(vendor_id, "other")
        vram = 0.0
        try:
            with open(os.path.join(device, "mem_info_vram_total"), encoding="ascii") as handle:
                vram = round(int(handle.read()) / 1024 ** 3, 1)
        except (OSError, ValueError):
            pass
        if vendor == "intel" or (vendor == "amd" and vram < 1):
            vram = 0.0  # integrated graphics share system RAM
        name = {"amd": "AMD Radeon", "nvidia": "NVIDIA GPU", "intel": "Intel Graphics"}.get(vendor, "GPU")
        gpus.append(GPU(f"{name} ({os.path.basename(card)})", vendor, vram, 0.0))
    return gpus


def _run(command: list[str], timeout: float = 8.0) -> str:
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=timeout,
                                creationflags=_NO_WINDOW)
        return result.stdout if result.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def _nvidia_gpus() -> list[GPU]:
    binary = shutil.which("nvidia-smi")
    if not binary and os.name == "nt":
        candidate = r"C:\Windows\System32\nvidia-smi.exe"
        binary = candidate if os.path.isfile(candidate) else None
    if not binary:
        return []
    out = _run([binary, "--query-gpu=name,memory.total,memory.free",
                "--format=csv,noheader,nounits"])
    gpus = []
    for line in out.splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) >= 3:
            try:
                gpus.append(GPU(parts[0], "nvidia", round(float(parts[1]) / 1024, 1),
                                round(float(parts[2]) / 1024, 1)))
            except ValueError:
                continue
    return gpus


def _windows_gpus() -> list[GPU]:
    """Adapter names plus dedicated VRAM from the registry (AdapterRAM in WMI
    is a 32-bit field and caps at 4 GB, so it is not used)."""
    script = (
        "$ErrorActionPreference='SilentlyContinue';"
        "Get-ItemProperty 'HKLM:\\SYSTEM\\ControlSet001\\Control\\Class\\"
        "{4d36e968-e325-11ce-bfc1-08002be10318}\\0*' | ForEach-Object {"
        "  $m = $_.'HardwareInformation.qwMemorySize';"
        "  if ($_.DriverDesc) { '{0}|{1}' -f $_.DriverDesc, $m } }"
    )
    out = _run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], 12)
    gpus: dict[str, GPU] = {}
    for line in out.splitlines():
        name, _, size = line.partition("|")
        name = name.strip()
        if not name or "basic display" in name.lower() or "virtual" in name.lower():
            continue
        try:
            vram = round(int(size.strip() or 0) / 1024 ** 3, 1)
        except ValueError:
            vram = 0.0
        vendor = _vendor(name)
        if vendor == "intel":
            vram = 0.0  # integrated: shares system RAM
        existing = gpus.get(name)
        if existing is None or vram > existing.vram_gb:
            gpus[name] = GPU(name, vendor, vram, 0.0)
    return list(gpus.values())


def probe() -> Hardware:
    total, free = memory()
    hw = Hardware(
        ram_total_gb=round(total, 1),
        ram_free_gb=round(free, 1),
        cpu=platform.processor() or platform.machine(),
        cpu_threads=os.cpu_count() or 0,
        platform=platform.platform(terse=True),
        probed_at=time.time(),
    )
    gpus: dict[str, GPU] = {}
    if os.name == "nt":
        for gpu in _windows_gpus():
            gpus[gpu.name] = gpu
    elif sys.platform.startswith("linux"):
        for gpu in _linux_gpus():
            if gpu.vendor != "nvidia":  # nvidia-smi below has the exact names and numbers
                gpus[gpu.name] = gpu
    for gpu in _nvidia_gpus():  # authoritative numbers when available
        gpus[gpu.name] = gpu
    if not gpus and platform.system() == "Darwin" and platform.machine() == "arm64":
        # Apple Silicon: unified memory, Metal can use most of it.
        gpus["Apple GPU"] = GPU("Apple GPU", "apple", round(total * 0.7, 1), 0.0)
    hw.gpus = sorted(gpus.values(), key=lambda g: g.vram_gb, reverse=True)
    return hw


_cache: Hardware | None = None
_lock = threading.Lock()
_probing = threading.Event()


def refresh_async() -> None:
    if _probing.is_set():
        return
    _probing.set()

    def worker() -> None:
        global _cache
        try:
            result = probe()
            with _lock:
                _cache = result
        finally:
            _probing.clear()

    threading.Thread(target=worker, name="hw-probe", daemon=True).start()


def snapshot() -> Hardware:
    """Cached hardware with live RAM numbers; never blocks on GPU probes."""
    with _lock:
        cached = _cache
    if cached is None:
        refresh_async()
        total, free = memory()
        return Hardware(round(total, 1), round(free, 1), platform.processor(),
                        os.cpu_count() or 0, platform.platform(terse=True), [], 0.0)
    total, free = memory()
    cached.ram_total_gb, cached.ram_free_gb = round(total, 1), round(free, 1)
    return cached


def is_ready() -> bool:
    return _cache is not None


def fingerprint(hw: Hardware | None = None) -> str:
    """Stable id for "this computer" so tuned settings follow the drive per host."""
    import hashlib
    import socket

    hw = hw or snapshot()
    gpu = hw.best_gpu.name if hw.best_gpu else "cpu"
    raw = f"{socket.gethostname()}|{platform.machine()}|{round(hw.ram_total_gb)}|{gpu}"
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


_live_cache: tuple[float, dict] | None = None


def live() -> dict:
    """Current RAM and (NVIDIA) GPU usage, cached for 2 s."""
    global _live_cache
    if _live_cache and time.time() - _live_cache[0] < 2:
        return _live_cache[1]
    total, free = memory()
    data: dict = {"ram_total_gb": round(total, 1), "ram_used_gb": round(total - free, 1), "gpu": None}
    binary = shutil.which("nvidia-smi") or (r"C:\Windows\System32\nvidia-smi.exe" if os.name == "nt" else None)
    if binary and os.path.exists(binary):
        out = _run([binary, "--query-gpu=memory.used,memory.total,utilization.gpu,temperature.gpu",
                    "--format=csv,noheader,nounits"], timeout=3)
        parts = [p.strip() for p in out.splitlines()[0].split(",")] if out.strip() else []
        if len(parts) >= 4:
            try:
                data["gpu"] = {"used_gb": round(float(parts[0]) / 1024, 1), "total_gb": round(float(parts[1]) / 1024, 1),
                               "util": int(float(parts[2])), "temp": int(float(parts[3]))}
            except ValueError:
                pass
    _live_cache = (time.time(), data)
    return data
