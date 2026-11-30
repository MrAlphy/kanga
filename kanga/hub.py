"""Model hub: curated picks, full Hugging Face search, per-file fit estimates
for *this* computer, one-click installs, and imports from LM Studio / Ollama.
"""

from __future__ import annotations

import json
import re
import threading
import time
from pathlib import Path
from typing import Any

import requests

from . import downloads, gguf, hardware, optimizer, paths

HF = "https://huggingface.co"
HTTP = requests.Session()
HTTP.headers.update({"User-Agent": "Kanga"})
QUANT_RE = re.compile(r"(?:^|[-_.])(?:UD-)?(IQ\d_[A-Z]+|Q\d_K_[A-Z]+|Q\d_K|Q\d_\d|Q\d_[A-Z]+|MXFP4(?:_MOE)?|BF16|F16|F32)"
                      r"(?=[-_.]|$)", re.IGNORECASE)

# ---------------------------------------------------------------------------
# curated catalogues
# ---------------------------------------------------------------------------

LLM_CATALOG: list[dict[str, Any]] = [  # verified Hugging Face repos; sizes and architectures are read live
    {'id': 'qwen3.5-2b', 'repo': 'unsloth/Qwen3.5-2B-GGUF', 'title': 'Qwen3.5 2B', 'params': 2, 'vision': True, 'tags': ['fast', 'multilingual'], 'iq': 2},
    {'id': 'qwen3.5-4b', 'repo': 'unsloth/Qwen3.5-4B-GGUF', 'title': 'Qwen3.5 4B', 'params': 4, 'vision': True, 'tags': ['fast', 'multilingual'], 'iq': 3},
    {'id': 'qwen3.5-9b', 'repo': 'unsloth/Qwen3.5-9B-GGUF', 'title': 'Qwen3.5 9B', 'params': 9, 'vision': True, 'tags': ['reasoning', 'multilingual', 'coding'], 'iq': 4},
    {'id': 'qwen3.5-27b', 'repo': 'unsloth/Qwen3.5-27B-GGUF', 'title': 'Qwen3.5 27B', 'params': 27, 'vision': True, 'tags': ['reasoning', 'coding', 'multilingual'], 'iq': 5},
    {'id': 'qwen3.5-35b-a3b', 'repo': 'unsloth/Qwen3.5-35B-A3B-GGUF', 'title': 'Qwen3.5 35B-A3B', 'params': 35, 'vision': True, 'tags': ['reasoning', 'multilingual'], 'iq': 5, 'active': 3, 'moe': True},
    {'id': 'qwen3.5-122b-a10b', 'repo': 'unsloth/Qwen3.5-122B-A10B-GGUF', 'title': 'Qwen3.5 122B-A10B', 'params': 122, 'vision': True, 'tags': ['reasoning', 'coding'], 'iq': 5, 'active': 10, 'moe': True},
    {'id': 'qwen3.6-35b-a3b', 'repo': 'unsloth/Qwen3.6-35B-A3B-GGUF', 'title': 'Qwen3.6 35B-A3B', 'params': 35, 'vision': True, 'tags': ['reasoning', 'coding', 'multilingual'], 'iq': 5, 'active': 3, 'moe': True},
    {'id': 'qwen3.8-27b', 'repo': 'unsloth/Qwen3.8-27B-GGUF', 'title': 'Qwen3.8 27B', 'params': 27, 'vision': True, 'tags': ['reasoning', 'coding', 'multilingual'], 'iq': 5},
    {'id': 'gemma-4-e2b', 'repo': 'unsloth/gemma-4-E2B-it-GGUF', 'title': 'Gemma 4 E2B', 'params': 5, 'vision': True, 'tags': ['fast', 'multilingual'], 'iq': 2, 'active': 2},
    {'id': 'gemma-4-e4b', 'repo': 'unsloth/gemma-4-E4B-it-GGUF', 'title': 'Gemma 4 E4B', 'params': 8, 'vision': True, 'tags': ['multilingual', 'writing'], 'iq': 3, 'active': 4},
    {'id': 'gemma-4-12b', 'repo': 'unsloth/gemma-4-12b-it-GGUF', 'title': 'Gemma 4 12B', 'params': 12, 'vision': True, 'tags': ['writing', 'multilingual'], 'iq': 4},
    {'id': 'gemma-4-26b-a4b', 'repo': 'unsloth/gemma-4-26B-A4B-it-GGUF', 'title': 'Gemma 4 26B-A4B', 'params': 26, 'vision': True, 'tags': ['writing', 'multilingual'], 'iq': 5, 'active': 4, 'moe': True},
    {'id': 'gemma-4-31b', 'repo': 'unsloth/gemma-4-31B-it-GGUF', 'title': 'Gemma 4 31B', 'params': 31, 'vision': True, 'tags': ['writing', 'multilingual', 'reasoning'], 'iq': 5},
    {'id': 'gpt-oss-20b', 'repo': 'unsloth/gpt-oss-20b-GGUF', 'title': 'gpt-oss 20B', 'params': 21, 'vision': False, 'tags': ['reasoning', 'coding'], 'iq': 5, 'active': 3.6, 'moe': True},
    {'id': 'gpt-oss-120b', 'repo': 'unsloth/gpt-oss-120b-GGUF', 'title': 'gpt-oss 120B', 'params': 117, 'vision': False, 'tags': ['reasoning', 'coding'], 'iq': 5, 'active': 5.1, 'moe': True},
    {'id': 'qwen3-0.6b', 'repo': 'unsloth/Qwen3-0.6B-GGUF', 'title': 'Qwen3 0.6B', 'params': 0.6, 'vision': False, 'tags': ['fast', 'tiny'], 'iq': 1},
    {'id': 'qwen3-1.7b', 'repo': 'unsloth/Qwen3-1.7B-GGUF', 'title': 'Qwen3 1.7B', 'params': 1.7, 'vision': False, 'tags': ['fast'], 'iq': 2},
    {'id': 'qwen3-4b-2507', 'repo': 'unsloth/Qwen3-4B-Instruct-2507-GGUF', 'title': 'Qwen3 4B Instruct 2507', 'params': 4, 'vision': False, 'tags': ['fast', 'multilingual'], 'iq': 3},
    {'id': 'qwen3-8b', 'repo': 'unsloth/Qwen3-8B-GGUF', 'title': 'Qwen3 8B', 'params': 8, 'vision': False, 'tags': ['reasoning', 'multilingual'], 'iq': 3},
    {'id': 'qwen3-14b', 'repo': 'unsloth/Qwen3-14B-GGUF', 'title': 'Qwen3 14B', 'params': 14, 'vision': False, 'tags': ['reasoning', 'multilingual'], 'iq': 4},
    {'id': 'qwen3-30b-a3b-2507', 'repo': 'unsloth/Qwen3-30B-A3B-Instruct-2507-GGUF', 'title': 'Qwen3 30B-A3B Instruct 2507', 'params': 30, 'vision': False, 'tags': ['multilingual', 'writing'], 'iq': 4, 'active': 3, 'moe': True},
    {'id': 'qwen3-32b', 'repo': 'unsloth/Qwen3-32B-GGUF', 'title': 'Qwen3 32B', 'params': 32, 'vision': False, 'tags': ['reasoning', 'coding'], 'iq': 4},
    {'id': 'qwen3-coder-30b', 'repo': 'unsloth/Qwen3-Coder-30B-A3B-Instruct-GGUF', 'title': 'Qwen3 Coder 30B-A3B', 'params': 30, 'vision': False, 'tags': ['coding'], 'iq': 5, 'active': 3, 'moe': True},
    {'id': 'qwen3-next-80b-a3b', 'repo': 'unsloth/Qwen3-Next-80B-A3B-Instruct-GGUF', 'title': 'Qwen3 Next 80B-A3B', 'params': 80, 'vision': False, 'tags': ['reasoning', 'multilingual'], 'iq': 5, 'active': 3, 'moe': True},
    {'id': 'qwen3-vl-8b', 'repo': 'unsloth/Qwen3-VL-8B-Instruct-GGUF', 'title': 'Qwen3-VL 8B', 'params': 8, 'vision': True, 'tags': ['vision', 'multilingual'], 'iq': 3},
    {'id': 'qwen3-vl-30b-a3b', 'repo': 'unsloth/Qwen3-VL-30B-A3B-Instruct-GGUF', 'title': 'Qwen3-VL 30B-A3B', 'params': 30, 'vision': True, 'tags': ['vision'], 'iq': 4, 'active': 3, 'moe': True},
    {'id': 'qwen2.5-vl-7b', 'repo': 'unsloth/Qwen2.5-VL-7B-Instruct-GGUF', 'title': 'Qwen2.5-VL 7B', 'params': 7, 'vision': True, 'tags': ['vision'], 'iq': 3},
    {'id': 'gemma-3-270m', 'repo': 'unsloth/gemma-3-270m-it-GGUF', 'title': 'Gemma 3 270M', 'params': 0.27, 'vision': False, 'tags': ['tiny', 'fast'], 'iq': 1},
    {'id': 'gemma-3-1b', 'repo': 'unsloth/gemma-3-1b-it-GGUF', 'title': 'Gemma 3 1B', 'params': 1, 'vision': False, 'tags': ['tiny', 'fast'], 'iq': 1},
    {'id': 'gemma-3-4b', 'repo': 'unsloth/gemma-3-4b-it-GGUF', 'title': 'Gemma 3 4B', 'params': 4, 'vision': True, 'tags': ['multilingual'], 'iq': 2},
    {'id': 'gemma-3-12b', 'repo': 'unsloth/gemma-3-12b-it-GGUF', 'title': 'Gemma 3 12B', 'params': 12, 'vision': True, 'tags': ['writing', 'multilingual'], 'iq': 3},
    {'id': 'gemma-3-27b', 'repo': 'unsloth/gemma-3-27b-it-GGUF', 'title': 'Gemma 3 27B', 'params': 27, 'vision': True, 'tags': ['writing', 'multilingual'], 'iq': 4},
    {'id': 'llama-3.2-1b', 'repo': 'unsloth/Llama-3.2-1B-Instruct-GGUF', 'title': 'Llama 3.2 1B', 'params': 1.2, 'vision': False, 'tags': ['tiny', 'fast'], 'iq': 1},
    {'id': 'llama-3.2-3b', 'repo': 'unsloth/Llama-3.2-3B-Instruct-GGUF', 'title': 'Llama 3.2 3B', 'params': 3.2, 'vision': False, 'tags': ['fast'], 'iq': 2},
    {'id': 'llama-3.1-8b', 'repo': 'unsloth/Llama-3.1-8B-Instruct-GGUF', 'title': 'Llama 3.1 8B', 'params': 8, 'vision': False, 'tags': ['writing'], 'iq': 3},
    {'id': 'llama-3.3-70b', 'repo': 'unsloth/Llama-3.3-70B-Instruct-GGUF', 'title': 'Llama 3.3 70B', 'params': 70, 'vision': False, 'tags': ['writing', 'reasoning'], 'iq': 4},
    {'id': 'llama-4-scout', 'repo': 'unsloth/Llama-4-Scout-17B-16E-Instruct-GGUF', 'title': 'Llama 4 Scout 109B-A17B', 'params': 109, 'vision': True, 'tags': ['multilingual'], 'iq': 4, 'active': 17, 'moe': True},
    {'id': 'ministral-3-3b', 'repo': 'unsloth/Ministral-3-3B-Instruct-2512-GGUF', 'title': 'Ministral 3 3B', 'params': 3, 'vision': False, 'tags': ['fast', 'multilingual'], 'iq': 2},
    {'id': 'ministral-3-8b', 'repo': 'unsloth/Ministral-3-8B-Instruct-2512-GGUF', 'title': 'Ministral 3 8B', 'params': 8, 'vision': False, 'tags': ['multilingual'], 'iq': 3},
    {'id': 'ministral-3-14b', 'repo': 'unsloth/Ministral-3-14B-Instruct-2512-GGUF', 'title': 'Ministral 3 14B', 'params': 14, 'vision': False, 'tags': ['multilingual', 'writing'], 'iq': 4},
    {'id': 'mistral-small-3.2', 'repo': 'unsloth/Mistral-Small-3.2-24B-Instruct-2506-GGUF', 'title': 'Mistral Small 3.2 24B', 'params': 24, 'vision': True, 'tags': ['writing', 'multilingual'], 'iq': 4},
    {'id': 'magistral-small', 'repo': 'unsloth/Magistral-Small-2509-GGUF', 'title': 'Magistral Small 24B', 'params': 24, 'vision': True, 'tags': ['reasoning'], 'iq': 4},
    {'id': 'devstral-small', 'repo': 'unsloth/Devstral-Small-2507-GGUF', 'title': 'Devstral Small 24B', 'params': 24, 'vision': False, 'tags': ['coding'], 'iq': 4},
    {'id': 'phi-4-mini', 'repo': 'unsloth/Phi-4-mini-instruct-GGUF', 'title': 'Phi-4 mini 3.8B', 'params': 3.8, 'vision': False, 'tags': ['fast', 'reasoning'], 'iq': 2},
    {'id': 'phi-4', 'repo': 'unsloth/phi-4-GGUF', 'title': 'Phi-4 14B', 'params': 14, 'vision': False, 'tags': ['reasoning', 'coding'], 'iq': 4},
    {'id': 'phi-4-reasoning-plus', 'repo': 'unsloth/Phi-4-reasoning-plus-GGUF', 'title': 'Phi-4 reasoning plus 14B', 'params': 14, 'vision': False, 'tags': ['reasoning'], 'iq': 4},
    {'id': 'deepseek-r1-qwen3-8b', 'repo': 'unsloth/DeepSeek-R1-0528-Qwen3-8B-GGUF', 'title': 'DeepSeek-R1 0528 (Qwen3 8B)', 'params': 8, 'vision': False, 'tags': ['reasoning'], 'iq': 4},
    {'id': 'glm-z1-9b', 'repo': 'unsloth/GLM-Z1-9B-0414-GGUF', 'title': 'GLM-Z1 9B', 'params': 9, 'vision': False, 'tags': ['reasoning'], 'iq': 3},
    {'id': 'glm-4-32b', 'repo': 'unsloth/GLM-4-32B-0414-GGUF', 'title': 'GLM-4 32B', 'params': 32, 'vision': False, 'tags': ['coding', 'writing'], 'iq': 4},
    {'id': 'glm-4.5-air', 'repo': 'unsloth/GLM-4.5-Air-GGUF', 'title': 'GLM-4.5 Air 106B-A12B', 'params': 106, 'vision': False, 'tags': ['coding', 'reasoning'], 'iq': 5, 'active': 12, 'moe': True},
    {'id': 'seed-oss-36b', 'repo': 'unsloth/Seed-OSS-36B-Instruct-GGUF', 'title': 'Seed-OSS 36B', 'params': 36, 'vision': False, 'tags': ['reasoning', 'long-context'], 'iq': 4},
    {'id': 'nemotron-3-nano-30b', 'repo': 'unsloth/Nemotron-3-Nano-30B-A3B-GGUF', 'title': 'Nemotron 3 Nano 30B-A3B', 'params': 30, 'vision': False, 'tags': ['reasoning'], 'iq': 4, 'active': 3, 'moe': True},
    {'id': 'granite-4-micro', 'repo': 'unsloth/granite-4.0-micro-GGUF', 'title': 'Granite 4.0 Micro 3B', 'params': 3, 'vision': False, 'tags': ['fast'], 'iq': 2},
    {'id': 'granite-4-h-tiny', 'repo': 'unsloth/granite-4.0-h-tiny-GGUF', 'title': 'Granite 4.0 H Tiny 7B-A1B', 'params': 7, 'vision': False, 'tags': ['fast', 'long-context'], 'iq': 2, 'active': 1, 'moe': True},
    {'id': 'granite-4-h-small', 'repo': 'unsloth/granite-4.0-h-small-GGUF', 'title': 'Granite 4.0 H Small 32B-A9B', 'params': 32, 'vision': False, 'tags': ['long-context'], 'iq': 4, 'active': 9, 'moe': True},
    {'id': 'smollm3-3b', 'repo': 'unsloth/SmolLM3-3B-GGUF', 'title': 'SmolLM3 3B', 'params': 3, 'vision': False, 'tags': ['fast', 'multilingual'], 'iq': 2},
    {'id': 'lfm2-8b-a1b', 'repo': 'unsloth/LFM2-8B-A1B-GGUF', 'title': 'LFM2 8B-A1B', 'params': 8, 'vision': False, 'tags': ['fast'], 'iq': 2, 'active': 1, 'moe': True},
    {'id': 'olmo-2-32b', 'repo': 'unsloth/OLMo-2-0325-32B-Instruct-GGUF', 'title': 'OLMo 2 32B (fully open)', 'params': 32, 'vision': False, 'tags': ['open-data'], 'iq': 4},
    {'id': 'aya-expanse-8b', 'repo': 'bartowski/aya-expanse-8b-GGUF', 'title': 'Aya Expanse 8B (23 languages)', 'params': 8, 'vision': False, 'tags': ['multilingual'], 'iq': 3},
    {'id': 'hy-mt3-1.8b', 'repo': 'tencent/Hy-MT3-1.8B-GGUF', 'title': 'Hunyuan-MT3 1.8B (translator)', 'params': 1.8, 'vision': False, 'tags': ['translation'], 'iq': 2},
    {'id': 'hy-mt3-7b', 'repo': 'tencent/Hy-MT3-7B-GGUF', 'title': 'Hunyuan-MT3 7B (translator)', 'params': 7, 'vision': False, 'tags': ['translation'], 'iq': 4},
]

IMAGE_PACKS: list[dict[str, Any]] = [
    {"id": "z-image-turbo", "title": "Z-Image Turbo", "recipe": "z-image-turbo",
     "tags": ["photoreal", "fast", "text-in-image"], "steps": 8, "vram_gb": 6,
     "components": {
         "diffusion_model": ("leejet/Z-Image-Turbo-GGUF", "z_image_turbo-Q4_K.gguf", "diffusion_models"),
         "llm": ("unsloth/Qwen3-4B-Instruct-2507-GGUF", "Qwen3-4B-Instruct-2507-Q4_K_M.gguf", "text_encoders"),
         "vae": ("Comfy-Org/z_image_turbo", "split_files/vae/ae.safetensors", "vae"),
     }},
    {"id": "flux2-klein-4b", "title": "FLUX.2 Klein 4B", "recipe": "flux2-klein-4b",
     "tags": ["artistic", "fast", "editing"], "steps": 4, "vram_gb": 6,
     "components": {
         "diffusion_model": ("leejet/FLUX.2-klein-4B-GGUF", "flux-2-klein-4b-Q8_0.gguf", "diffusion_models"),
         "llm": ("unsloth/Qwen3-4B-GGUF", "Qwen3-4B-Q4_K_M.gguf", "text_encoders"),
         "vae": ("Comfy-Org/flux2-klein-4B", "split_files/vae/flux2-vae.safetensors", "vae"),
     }},
    {"id": "sdxl-turbo", "title": "SDXL Turbo", "recipe": "sdxl-turbo",
     "tags": ["instant", "1-step"], "steps": 1, "vram_gb": 7,
     "components": {
         "model": ("stabilityai/sdxl-turbo", "sd_xl_turbo_1.0_fp16.safetensors", "checkpoints"),
     }},
]


# ---------------------------------------------------------------------------
# Hugging Face
# ---------------------------------------------------------------------------

_tree_cache: dict[str, tuple[float, list[dict[str, Any]]]] = {}


def quant_of(name: str) -> str:
    match = QUANT_RE.search(Path(name).stem)
    return match.group(1).upper() if match else ""


def repo_tree(repo: str) -> list[dict[str, Any]]:
    cached = _tree_cache.get(repo)
    if cached and time.time() - cached[0] < 600:
        return cached[1]
    url: str | None = f"{HF}/api/models/{repo}/tree/main?recursive=true"
    files: list[dict[str, Any]] = []
    pages = 0
    while url and pages < 10:
        response = HTTP.get(url, timeout=25, allow_redirects=True)
        response.raise_for_status()
        pages += 1
        for entry in response.json():
            if entry.get("type") != "file":
                continue
            files.append({"path": entry["path"], "size_bytes": int(entry.get("size") or 0),
                          "sha256": (entry.get("lfs") or {}).get("oid", "")})
        url = response.links.get("next", {}).get("url")
    _tree_cache[repo] = (time.time(), files)
    return files


SHARD_RE = re.compile(r"-\d{5}-of-\d{5}\.gguf$")


def gguf_files(repo: str) -> list[dict[str, Any]]:
    out = []
    for f in repo_tree(repo):
        name = f["path"].rsplit("/", 1)[-1]
        if not name.lower().endswith(".gguf"):
            continue
        lowered = name.lower()
        out.append({**f, "name": name, "quant": quant_of(name), "size_gb": round(f["size_bytes"] / optimizer.GB, 2),
                    "projector": "mmproj" in lowered,
                    "auxiliary": "mmproj" not in lowered and gguf.is_auxiliary_name(name),
                    "sharded": bool(SHARD_RE.search(name)), "parts": [f["path"]]})
    # Split models (name-00001-of-00003.gguf ...) become one entry: first part, summed size.
    singles = [f for f in out if not f["sharded"]]
    groups: dict[str, list[dict[str, Any]]] = {}
    for f in out:
        if f["sharded"]:
            groups.setdefault(SHARD_RE.sub("", f["path"]), []).append(f)
    for parts in groups.values():
        parts.sort(key=lambda f: f["name"])
        if not parts[0]["name"].endswith(f"-00001-of-{len(parts):05d}.gguf"):
            continue  # incomplete listing
        total = sum(p["size_bytes"] for p in parts)
        singles.append({**parts[0], "size_bytes": total, "size_gb": round(total / optimizer.GB, 2),
                        "sharded": False, "split": len(parts), "parts": [p["path"] for p in parts]})
    return sorted(singles, key=lambda f: f["size_bytes"])


def search(query: str, kind: str = "llm", limit: int = 30, sort: str = "downloads") -> list[dict[str, Any]]:
    params: dict[str, Any] = {"sort": sort, "direction": -1, "limit": max(1, min(limit, 100)),
                              "full": "false"}
    if query:
        params["search"] = query
    if kind == "llm":
        params["filter"] = "gguf"
    elif kind == "image":
        params["pipeline_tag"] = "text-to-image"
    response = HTTP.get(f"{HF}/api/models", params=params, timeout=25)
    response.raise_for_status()
    return [{"id": m.get("id", ""), "downloads": m.get("downloads", 0), "likes": m.get("likes", 0),
             "updated": (m.get("lastModified") or "")[:10], "pipeline": m.get("pipeline_tag", ""),
             "tags": [t for t in m.get("tags", []) if not t.startswith(("region:", "license:", "base_model:"))][:8]}
            for m in response.json() if isinstance(m, dict)]


META_CACHE = paths.DATA_DIR / "cache" / "gguf-meta"


def remote_meta(repo: str, path: str) -> dict[str, Any]:
    """Read a GGUF header straight from Hugging Face with an HTTP Range request
    (the header sits at the start of the file), so plans use the real
    architecture before anything is downloaded. Cached on the drive."""
    key = META_CACHE / (re.sub(r"[^\w.\-]", "_", f"{repo}__{path}") + ".json")
    try:
        return json.loads(key.read_text("utf-8"))
    except (OSError, ValueError):
        pass
    meta: dict[str, Any] = {}
    for size in (6, 24, 64):
        response = HTTP.get(f"{HF}/{repo}/resolve/main/{path}", timeout=60,
                            headers={"Range": f"bytes=0-{size * 1024 * 1024 - 1}"})
        if response.status_code not in (200, 206):
            break
        meta = gguf.normalise(gguf.read_raw(response.content[: size * 1024 * 1024]))
        if meta.get("layers"):
            break
    if meta.get("layers"):
        meta.pop("size_bytes", None)
        key.parent.mkdir(parents=True, exist_ok=True)
        key.write_text(json.dumps(meta), "utf-8")
    return meta


def rank_repo(repo: str, profile: str = "smart", catalog_entry: dict[str, Any] | None = None) -> dict[str, Any]:
    files = gguf_files(repo)
    models = [f for f in files if not f["projector"] and not f["auxiliary"] and not f["sharded"]]
    projectors = [f for f in files if f["projector"]]
    hint = None
    if models:
        try:  # every quant shares the architecture: read the smallest header once
            hint = remote_meta(repo, models[0]["path"]) or None
        except requests.RequestException:
            hint = None
    if hint is None and catalog_entry:
        hint = optimizer.estimate_meta_from_size(0, catalog_entry.get("active") or catalog_entry["params"])
    ranked = optimizer.rank_files(models, hint, profile, hardware.snapshot())
    return {"repo": repo, "files": ranked, "projectors": projectors, "budget": optimizer.budget(),
            "architecture": hint or {}}


_warming = threading.Event()


def _repo_cache(repo: str) -> Path:
    return META_CACHE / (re.sub(r"[^\w.\-]", "_", repo) + "__repo.json")


def _repo_info(repo: str) -> dict[str, Any] | None:
    try:
        return json.loads(_repo_cache(repo).read_text("utf-8"))
    except (OSError, ValueError):
        return None


def warm_catalog() -> None:
    """Fetch real architectures + Q4 sizes for the catalogue in the background."""
    if _warming.is_set():
        return
    _warming.set()

    def worker() -> None:
        try:
            budget = optimizer.budget()
            reach_gb = budget["limit_gb"] + budget["ram_gb"] * 0.7
            for entry in sorted(LLM_CATALOG, key=lambda e: e["params"]):
                if _repo_info(entry["repo"]) or entry["params"] * 0.6 > reach_gb:
                    continue
                try:
                    files = [f for f in gguf_files(entry["repo"]) if not f["projector"] and not f["auxiliary"] and not f["sharded"]]
                    if not files:
                        continue
                    meta = remote_meta(entry["repo"], files[0]["path"])
                    q4 = next((f for f in files if f["quant"] in {"Q4_K_M", "MXFP4", "MXFP4_MOE"}), files[len(files) // 2])
                    _repo_cache(entry["repo"]).write_text(json.dumps({"meta": meta, "q4": q4["size_bytes"]}), "utf-8")
                except Exception:  # noqa: BLE001 - offline is fine, estimates remain
                    continue
        finally:
            _warming.clear()

    threading.Thread(target=worker, name="hub-warm", daemon=True).start()


def recommend(profile: str = "smart") -> list[dict[str, Any]]:
    """Catalogue entries with a plan for this computer. Uses real architectures
    once fetched (see :func:`warm_catalog`), size estimates before that."""
    warm_catalog()
    rules = optimizer.PROFILES.get(profile, optimizer.PROFILES["smart"])
    out = []
    for entry in LLM_CATALOG:
        cached = _repo_info(entry["repo"])
        if cached and cached.get("meta"):
            size = int(cached["q4"])
            meta = {**cached["meta"], "size_bytes": size}
            exact = True
        else:
            size = int(entry["params"] * 0.6 * optimizer.GB)
            meta = optimizer.estimate_meta_from_size(size, entry.get("active") or entry["params"])
            meta["context_length"] = 131072 if entry["params"] >= 4 else 32768
            if entry.get("moe"):
                meta.update(experts=32, experts_used=4)
            exact = False
        plan = optimizer.plan(meta, profile, size_bytes=size)
        fit = plan.device if plan.fits else "too_big"
        score = entry["iq"] * 20
        score -= {"gpu": 0, "moe_offload": 6, "partial": 35, "cpu": 15, "too_big": 200}.get(fit, 0)
        score -= max(0, (min(rules["floor"], meta.get("context_length") or rules["floor"]) - plan.ctx)) / 1024
        if "translation" in entry["tags"]:
            score -= 30  # specialists are not general picks
        out.append({**entry, "est_size_gb": round(size / optimizer.GB, 1), "fit": fit, "plan": plan.to_dict(),
                    "score": round(score, 1), "exact": exact})
    best = max((e for e in out if e["plan"]["fits"] and "translation" not in e["tags"]),
               key=lambda e: e["score"], default=None)
    for entry in out:
        entry["recommended"] = best is not None and entry["id"] == best["id"]
    out.sort(key=lambda e: e["score"], reverse=True)
    return out


# ---------------------------------------------------------------------------
# installs
# ---------------------------------------------------------------------------

def _download(repo: str, path: str, target: Path, kind: str, label: str, meta: dict[str, Any]) -> dict[str, Any]:
    info = next((f for f in repo_tree(repo) if f["path"] == path), None)
    if info is None:
        raise FileNotFoundError(f"{repo}/{path}")
    if target.is_file() and (not info["size_bytes"] or target.stat().st_size == info["size_bytes"]):
        return {"status": "done", "target": str(target), "skipped": True}
    return downloads.start(f"{HF}/{repo}/resolve/main/{path}", target, kind=kind, label=label,
                           sha256=info["sha256"], size=info["size_bytes"], meta=meta)


def install_llm(repo: str, file: str = "", profile: str = "smart", with_vision: bool = True) -> dict[str, Any]:
    entry = next((e for e in LLM_CATALOG if e["repo"] == repo), None)
    ranking = rank_repo(repo, profile, entry)
    choice = next((f for f in ranking["files"] if f["path"] == file), None) if file else \
        next(iter(ranking["files"]), None)
    if choice is None:
        raise FileNotFoundError("no usable GGUF file")
    folder = paths.LLM_DIR / repo.replace("/", "__")
    label = f"{repo.split('/')[-1]} · {choice['quant'] or choice['name']}"
    parts = choice.get("parts") or [choice["path"]]
    jobs = [_download(repo, part, folder / part.rsplit("/", 1)[-1], "llm",
                      label + (f" ({i + 1}/{len(parts)})" if len(parts) > 1 else ""), {"repo": repo})
            for i, part in enumerate(parts)]
    if with_vision and ranking["projectors"]:
        preferred = sorted(ranking["projectors"], key=lambda f: ("F16" not in f["name"].upper(), f["size_bytes"]))
        proj = preferred[0]
        jobs.append(_download(repo, proj["path"], folder / proj["name"], "llm",
                              f"{repo.split('/')[-1]} · vision", {"repo": repo, "projector": True}))
    return {"ok": True, "file": choice["name"], "jobs": jobs,
            "model_id": f"{folder.name}/{choice['name']}"}


def install_image_pack(pack_id: str) -> dict[str, Any]:
    pack = next((p for p in IMAGE_PACKS if p["id"] == pack_id), None)
    if pack is None:
        raise KeyError(pack_id)
    jobs, selection = [], {}
    for slot, (repo, path, category) in pack["components"].items():
        name = path.rsplit("/", 1)[-1]
        target = paths.IMAGE_DIR / category / name
        jobs.append(_download(repo, path, target, "image", f"{pack['title']} · {slot}", {"pack": pack_id}))
        selection[slot] = f"{category}/{name}"
    return {"ok": True, "jobs": jobs, "recipe": pack["recipe"], "models": selection}


def image_pack_status() -> list[dict[str, Any]]:
    out = []
    for pack in IMAGE_PACKS:
        have = all((paths.IMAGE_DIR / cat / path.rsplit("/", 1)[-1]).is_file()
                   for _, path, cat in pack["components"].values())
        out.append({k: v for k, v in pack.items() if k != "components"} | {
            "installed": have,
            "models": {slot: f"{cat}/{path.rsplit('/', 1)[-1]}" for slot, (_, path, cat) in pack["components"].items()},
        })
    return out
