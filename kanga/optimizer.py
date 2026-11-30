"""Model x hardware optimizer.

Goal: **the most intelligence with the most context**, without crippling either.

Memory model (per llama.cpp)::

    VRAM = weights_on_gpu + kv_cache(ctx) + compute_buffers + safety margin
    kv_cache(ctx) = ctx * layers * kv_heads * (key_len + value_len) * bytes(cache type)

Decisions, in order of quality impact:

1. Keep every layer on the GPU when at all possible (partial offload costs 3-10x speed).
2. KV cache: F16 (lossless) -> Q8_0 (practically lossless, half the memory) ->
   Q4_0 only when the context would otherwise collapse below a useful size.
3. Context: as large as fits, up to what the model was trained for. ``smart``
   gets there with a lossless or near-lossless KV cache (F16/Q8) and uses Q4
   only to reach a useful minimum; ``context`` takes whichever cache type gives
   the most tokens and - when enabled - stretches past the trained length with
   YaRN; ``speed`` keeps 16k for the fastest prompt processing.
4. Sliding-window layers (Gemma, gpt-oss...) only ever hold their window, so
   those models reach very long contexts in little memory.

For a whole repository (many quantisations) :func:`rank_files` picks the
highest-quality file that still leaves a useful context fully on the GPU -
"cut as little as possible".
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from . import hardware

GB = 1024 ** 3
MB = 1024 ** 2
CACHE_BYTES = {"f16": 2.0, "q8_0": 34 / 32, "q4_0": 18 / 32}
QUANT_QUALITY = {  # rough perplexity-based ranking, higher is better
    "F32": 100, "BF16": 99, "F16": 99, "Q8_0": 97, "Q6_K": 95, "Q5_K_M": 93, "Q5_K_S": 92,
    "Q5_0": 91, "Q4_K_M": 90, "Q4_K_S": 88, "IQ4_XS": 88, "IQ4_NL": 88, "MXFP4": 89,
    "Q4_0": 86, "Q4_1": 87, "IQ3_M": 82, "IQ3_S": 81, "Q3_K_L": 82, "Q3_K_M": 80,
    "IQ3_XS": 78, "Q3_K_S": 76, "IQ3_XXS": 75, "Q2_K": 68, "IQ2_M": 66, "IQ2_S": 62,
    "Q2_K_S": 64, "IQ2_XS": 60, "IQ2_XXS": 55, "IQ1_M": 45, "IQ1_S": 40,
}
PROFILES = {
    # target context, minimum acceptable context before we trade quality for room
    "smart": {"target": 1 << 30, "floor": 16384},
    "context": {"target": 1 << 30, "floor": 32768},
    "speed": {"target": 16384, "floor": 8192},
}


@dataclass
class Plan:
    ctx: int
    cache_type: str
    flash_attn: bool
    gpu_layers: int          # -1 = all
    device: str              # gpu | partial | cpu
    weights_gb: float
    kv_gb: float
    total_gb: float
    budget_gb: float
    fits: bool
    note: str
    rope_scale: float = 1.0   # > 1: YaRN context extension
    orig_ctx: int = 0         # the trained context, when extended

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def kv_bytes_per_token(meta: dict[str, Any], cache_type: str = "f16") -> float:
    """Bytes of KV cache per context token, counting only layers that keep
    the full context (sliding-window layers are a fixed cost, SSM/linear
    attention layers have none)."""
    layers = meta.get("layers") or 32
    full = meta.get("kv_full_layers") or layers
    kv_heads = meta.get("kv_heads") or meta.get("heads") or 8
    k = meta.get("key_length") or 128
    v = meta.get("value_length") or k
    return full * kv_heads * (k + v) * CACHE_BYTES[cache_type]


def kv_fixed_gb(meta: dict[str, Any], cache_type: str = "f16") -> float:
    """Sliding-window layers: llama.cpp keeps only `window` tokens for them."""
    swa = meta.get("kv_swa_layers") or 0
    window = meta.get("sliding_window") or 0
    if not swa or not window:
        return 0.0
    kv_heads = meta.get("kv_heads") or 8
    k = meta.get("key_length") or 128
    v = meta.get("value_length") or k
    return swa * kv_heads * (k + v) * CACHE_BYTES[cache_type] * (window + 512) / GB


def gpu_weight_share(meta: dict[str, Any]) -> float:
    """Share of the weights that must sit on the GPU for good speed. For MoE
    models the routed experts can live in system RAM (llama.cpp `--fit`
    places them), so only attention + shared weights are required."""
    experts = meta.get("experts") or 0
    used = meta.get("experts_used") or 0
    if experts >= 4 and used:
        return min(0.35, 0.08 + used / experts)
    return 1.0


def embeddings_on_cpu_gb(meta: dict[str, Any], weights_gb: float) -> float:
    """llama.cpp keeps the token-embedding table in system RAM (it is only a
    lookup), so that part of the file never takes VRAM. Large vocabularies
    (Qwen3.5, Gemma: 250K tokens) make this half a gigabyte or more."""
    vocab, embd = meta.get("vocab") or 0, meta.get("embedding") or 0
    if not vocab or not embd:
        return 0.0
    return min(vocab * embd * 0.6 / GB, weights_gb * 0.15)


def compute_overhead_gb(meta: dict[str, Any], ctx: int) -> float:
    """Compute buffers: graph scratch (grows with width and ctx) plus the
    logits buffer (vocabulary x micro-batch of 512 x fp32)."""
    embd = meta.get("embedding") or 4096
    vocab = meta.get("vocab") or 152_000
    logits = vocab * 512 * 4 / GB
    return 0.3 + embd / 4096 * 0.25 + ctx / 131072 * 0.35 + logits


def budget(hw: hardware.Hardware | None = None, live: bool = False) -> dict[str, Any]:
    """Memory the model may use. ``live`` also subtracts what other programs
    hold on the GPU right now (browsers, games, the desktop) - used just before
    loading, so the model never spills out of VRAM (that costs 10-30x speed)."""
    hw = hw or hardware.snapshot()
    gpu = hw.best_gpu
    if gpu and gpu.vram_gb >= 2.5:
        # Leave room for the desktop/compositor and other apps.
        usable = max(gpu.vram_gb - max(0.6, gpu.vram_gb * 0.08), 1.0)
        if live:
            now = (hardware.live() or {}).get("gpu") or {}
            if now.get("total_gb"):
                free = float(now["total_gb"]) - float(now.get("used_gb") or 0)
                usable = max(min(usable, free - 0.45), 1.0)
        return {"device": "gpu", "gpu": gpu.name, "vram_gb": gpu.vram_gb, "limit_gb": round(usable, 2),
                "ram_gb": hw.ram_total_gb}
    return {"device": "cpu", "gpu": gpu.name if gpu else "", "vram_gb": 0.0,
            "limit_gb": round(max(hw.ram_total_gb * 0.55, 2.0), 2), "ram_gb": hw.ram_total_gb}


def _round_ctx(ctx: float) -> int:
    if ctx >= 8192:
        return int(ctx // 4096 * 4096)
    return int(max(ctx, 0) // 1024 * 1024)


def plan(meta: dict[str, Any], profile: str = "smart", hw: hardware.Hardware | None = None,
         ctx_override: int = 0, size_bytes: int | None = None, extend: bool = False, live: bool = False) -> Plan:
    """Best plan for this model on this machine. ``extend`` (only with the
    ``context`` profile) allows up to 4x the trained context through YaRN."""
    p = _plan(meta, profile, hw, ctx_override, size_bytes, extend and profile == "context", live)
    trained = meta.get("context_length") or 8192
    if p.ctx > trained:
        p.rope_scale = round(p.ctx / trained, 3)
        p.orig_ctx = trained
        p.note = "yarn_extended"
    return p


def _plan(meta: dict[str, Any], profile: str, hw: hardware.Hardware | None, ctx_override: int,
          size_bytes: int | None, extend: bool, live: bool = False) -> Plan:
    rules = PROFILES.get(profile, PROFILES["smart"])
    info = budget(hw, live)
    limit = info["limit_gb"]
    weights = (size_bytes if size_bytes is not None else meta.get("size_bytes", 0)) / GB
    gpu_weights = weights - embeddings_on_cpu_gb(meta, weights)
    trained = meta.get("context_length") or 8192
    ceiling = min(trained * 4, 1 << 20) if extend and not meta.get("hybrid") else trained
    cap = min(ceiling, rules["target"])
    if ctx_override:
        cap = min(ctx_override, ceiling)
    greedy = profile == "context"

    def fit(cache: str, room_gb: float) -> int:
        per = kv_bytes_per_token(meta, cache)
        if per <= 0:
            return cap
        def need(ctx: int) -> float:
            return ctx * per / GB + compute_overhead_gb(meta, ctx) + kv_fixed_gb(meta, cache)

        room_gb -= max(0.25, room_gb * 0.05)  # headroom: estimates are never exact
        if need(cap) <= room_gb:
            return _round_ctx(cap)
        low, high = 0, cap  # memory grows with ctx: binary search the largest that fits
        while high - low > 256:
            middle = (low + high) // 2
            low, high = (middle, high) if need(middle) <= room_gb else (low, middle)
        return _round_ctx(low)

    share = gpu_weight_share(meta)
    if share < 1.0 and weights > limit * 0.85 and info["device"] == "gpu":
        # MoE larger than VRAM: dense part + KV on the GPU, experts in RAM.
        resident = weights * share
        room = limit - resident
        if room > 0.5 and weights - resident <= info["ram_gb"] * 0.7:
            fits_by = {c: fit(c, room) for c in ("f16", "q8_0", "q4_0")}
            floor = min(rules["floor"], cap)
            cache = "f16" if fits_by["f16"] >= cap else "q8_0" if fits_by["q8_0"] >= floor else "q4_0"
            ctx = fits_by[cache]
            kv = kv_bytes_per_token(meta, cache) * ctx / GB + kv_fixed_gb(meta, cache)
            return Plan(ctx, cache, True, -1, "moe_offload", round(weights, 2), round(kv, 2),
                        round(weights + kv + compute_overhead_gb(meta, ctx), 2), limit, True, "moe_experts_in_ram")

    room = limit - gpu_weights
    gpu_plan: Plan | None = None
    # A full-GPU plan this short is worse than moving a few layers to the CPU
    # (another program - a game, another AI app - is holding most of the VRAM).
    too_short = {"smart": 8192, "context": 16384}.get(profile, 2048)
    if room > 0.3:
        fits_by = {cache: fit(cache, room) for cache in ("f16", "q8_0", "q4_0")}
        floor = min(rules["floor"], cap)
        if greedy:  # the most tokens; the lighter quantisation wins ties
            best = max(fits_by.values())
            cache = next(c for c in ("f16", "q8_0", "q4_0") if fits_by[c] >= best)
        elif fits_by["f16"] >= cap:
            cache = "f16"                      # lossless and nothing to gain
        elif fits_by["q8_0"] >= floor:
            cache = "q8_0"                     # ~lossless, twice the context of f16
        elif fits_by["q4_0"] >= floor:
            cache = "q4_0"                     # only to keep a usable context
        else:
            cache = max(fits_by, key=lambda c: fits_by[c])
        ctx = fits_by[cache]
        if ctx >= 2048:
            kv = kv_bytes_per_token(meta, cache) * ctx / GB + kv_fixed_gb(meta, cache)
            total = gpu_weights + kv + compute_overhead_gb(meta, ctx)
            device = info["device"]
            note = "full_gpu" if device == "gpu" else "cpu_ram"
            if ctx < min(rules["floor"], cap):
                note = "context_limited"
            gpu_plan = Plan(ctx, cache, cache != "f16" or device == "gpu", -1, device,
                            round(weights, 2), round(kv, 2), round(total, 2), limit, True, note)
            if device != "gpu" or ctx >= min(too_short, cap):
                return gpu_plan

    # Does not fit on the GPU: offload part of the layers to system RAM.
    # KV of the layers on the CPU lives in RAM, so VRAM + RAM together bound the
    # context; long prompts are slow on the CPU, hence the 64K ceiling.
    ram_limit = max(info["ram_gb"] * 0.6, 2.0)
    cache = "q8_0"
    pool = limit + ram_limit - weights
    per = kv_bytes_per_token(meta, cache)

    def need(n: int) -> float:
        return n * per / GB + compute_overhead_gb(meta, n) + kv_fixed_gb(meta, cache)

    want = min(cap, 65536)
    if per <= 0 or need(want) <= pool * 0.9:
        ctx = want
    else:
        low, high = 0, want
        while high - low > 256:
            middle = (low + high) // 2
            low, high = (middle, high) if need(middle) <= pool * 0.9 else (low, middle)
        ctx = low
    ctx = _round_ctx(ctx)
    if ctx < 4096:  # nothing useful fits: report it as too big, with no context
        ctx = 0
    kv = per * ctx / GB + (kv_fixed_gb(meta, cache) if ctx else 0)
    total = weights + kv + compute_overhead_gb(meta, max(ctx, 4096))
    layers = meta.get("layers") or 32
    if info["device"] == "gpu":
        # each GPU layer brings its share of the KV cache along
        gpu_share = max(limit - compute_overhead_gb(meta, max(ctx, 4096)), 0) / max(weights + kv, 0.01)
        gpu_layers = max(0, min(layers, int(layers * gpu_share)))
    else:
        gpu_layers = 0
    fits = bool(ctx) and total <= limit + ram_limit
    if gpu_plan is not None and (not fits or ctx < gpu_plan.ctx * 2):
        return gpu_plan
    return Plan(ctx, cache, True, gpu_layers, "partial" if gpu_layers else "cpu",
                round(weights, 2), round(kv, 2), round(total, 2), limit, fits,
                "partial_offload" if fits else "too_big")


def max_context_table(meta: dict[str, Any], hw: hardware.Hardware | None = None,
                      size_bytes: int | None = None) -> dict[str, int]:
    """Largest fully-on-GPU context per cache type - shown in the UI."""
    out = {}
    for cache in ("f16", "q8_0", "q4_0"):
        info = budget(hw)
        weights = (size_bytes if size_bytes is not None else meta.get("size_bytes", 0)) / GB
        per = kv_bytes_per_token(meta, cache)
        room = info["limit_gb"] - weights - compute_overhead_gb(meta, 32768)
        ctx = min(meta.get("context_length") or 8192, room * GB / per) if per and room > 0 else 0
        out[cache] = _round_ctx(ctx)
    return out


def estimate_meta_from_size(size_bytes: int, params_b: float = 0.0) -> dict[str, Any]:
    """Rough architecture guess for files we have not downloaded yet."""
    params = params_b or size_bytes / GB / 0.58  # Q4_K_M ~0.58 bytes/param
    if params <= 1.5:
        layers, kv, k = 24, 2, 64
    elif params <= 4.5:
        layers, kv, k = 36, 8, 128
    elif params <= 9:
        layers, kv, k = 32, 8, 128
    elif params <= 15:
        layers, kv, k = 40, 8, 128
    elif params <= 35:
        layers, kv, k = 64, 8, 128
    else:
        layers, kv, k = 80, 8, 128
    return {"layers": layers, "kv_heads": kv, "key_length": k, "value_length": k,
            "context_length": 32768, "embedding": 4096, "size_bytes": size_bytes}


def rank_files(files: list[dict[str, Any]], meta_hint: dict[str, Any] | None = None,
               profile: str = "smart", hw: hardware.Hardware | None = None) -> list[dict[str, Any]]:
    """Annotate quant files with plan + score; best first."""
    rules = PROFILES.get(profile, PROFILES["smart"])
    ranked = []
    for item in files:
        meta = dict(meta_hint or estimate_meta_from_size(item["size_bytes"]))
        meta["size_bytes"] = item["size_bytes"]
        p = plan(meta, profile, hw, size_bytes=item["size_bytes"])
        quality = QUANT_QUALITY.get(item.get("quant", "").upper(), 70)
        score = quality
        if p.device == "partial":
            score -= 25
        elif p.device == "cpu" and budget(hw)["device"] == "gpu":
            score -= 40
        if not p.fits:
            score -= 100
        if p.ctx < rules["floor"]:
            score -= (rules["floor"] - p.ctx) / rules["floor"] * 20
        # Intelligence x context: a slightly smaller quant that triples the usable
        # context beats a bigger one squeezed into a short, heavily quantised cache.
        score += min(p.ctx, 131072) / 131072 * 6
        if p.cache_type == "q4_0":
            score -= 2.5
        ranked.append({**item, "plan": p.to_dict(), "quality": quality, "score": round(score, 1)})
    ranked.sort(key=lambda r: r["score"], reverse=True)
    if ranked:
        ranked[0]["best"] = True
    return ranked


def server_args(p: Plan) -> list[str]:
    # Context and cache precision are our decision; the number of GPU layers is
    # left to llama.cpp's `--fit`, which measures real free memory at load time.
    args = ["-c", str(p.ctx), "--cache-type-k", p.cache_type, "--cache-type-v", p.cache_type,
            "--flash-attn", "on" if p.flash_attn else "auto"]
    if p.device == "cpu":
        args += ["-ngl", "0"]
    if p.rope_scale > 1:
        args += ["--rope-scaling", "yarn", "--rope-scale", f"{p.rope_scale:g}", "--yarn-orig-ctx", str(p.orig_ctx)]
    # Reuse the cached prompt even when earlier turns were trimmed or summarised.
    args += ["--cache-reuse", "256"]
    return args
