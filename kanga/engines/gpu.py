"""GPU arbitration between the text engine (llama.cpp) and the image engine
(stable-diffusion.cpp).

On an 8 GB card a tuned chat model fills the GPU, so both engines cannot be
resident at once. Before one engine loads, the other is unloaded when their
combined footprint would not fit. On large cards both stay loaded.
"""

from __future__ import annotations

from .. import hardware, optimizer

IMAGE_RESERVE_GB = 7.0  # typical resident size of a modern image pipeline at 1024px


def _vram() -> float:
    gpu = hardware.snapshot().best_gpu
    return gpu.vram_gb if gpu else 0.0


def both_fit(llm_total_gb: float) -> bool:
    vram = _vram()
    return vram > 0 and llm_total_gb + IMAGE_RESERVE_GB <= optimizer.budget()["limit_gb"]


def make_room_for(engine: str) -> bool:
    """Unload the other engine if needed. Returns True when something was unloaded."""
    from . import image, llm

    plan = (llm.state().get("plan") or {})
    llm_total = float(plan.get("total_gb") or 0)
    if engine == "image":
        if llm.state()["running"] and not both_fit(llm_total):
            llm.stop()
            return True
    elif engine == "llm":
        if image.running() and not both_fit(llm_total or optimizer.budget()["limit_gb"]):
            image.stop()
            return True
    return False
