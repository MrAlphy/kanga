"""Model hub: curated picks, full Hugging Face search, per-file fit estimates
for *this* computer, one-click installs, and imports from LM Studio / Ollama.
"""

from __future__ import annotations

import json
import os
import re
import shutil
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

LLM_CATALOG: list[dict[str, Any]] = [
    {"id": "qwen3.5-2b", "repo": "unsloth/Qwen3.5-2B-GGUF", "title": "Qwen3.5 2B", "params": 2,
     "vision": True, "tags": ["fast", "multilingual"], "iq": 2},
    {"id": "qwen3.5-4b", "repo": "unsloth/Qwen3.5-4B-GGUF", "title": "Qwen3.5 4B", "params": 4,
     "vision": True, "tags": ["fast", "multilingual"], "iq": 3},
    {"id": "gemma-4-e4b", "repo": "unsloth/gemma-4-E4B-it-GGUF", "title": "Gemma 4 E4B", "params": 8,
     "active": 4, "vision": True, "tags": ["multilingual", "writing"], "iq": 3},
    {"id": "qwen3.5-9b", "repo": "unsloth/Qwen3.5-9B-GGUF", "title": "Qwen3.5 9B", "params": 9,
     "vision": True, "tags": ["reasoning", "multilingual", "coding"], "iq": 4},
    {"id": "gemma-4-12b", "repo": "unsloth/gemma-4-12b-it-GGUF", "title": "Gemma 4 12B", "params": 12,
     "vision": True, "tags": ["writing", "multilingual"], "iq": 4},
    {"id": "gpt-oss-20b", "repo": "unsloth/gpt-oss-20b-GGUF", "title": "gpt-oss 20B", "params": 21,
     "active": 3.6, "vision": False, "tags": ["reasoning", "coding"], "iq": 5, "moe": True},
    {"id": "gemma-4-26b-a4b", "repo": "unsloth/gemma-4-26B-A4B-it-GGUF", "title": "Gemma 4 26B-A4B",
     "params": 26, "active": 4, "vision": True, "tags": ["writing", "multilingual"], "iq": 5, "moe": True},
    {"id": "qwen3.6-35b-a3b", "repo": "unsloth/Qwen3.6-35B-A3B-GGUF", "title": "Qwen3.6 35B-A3B",
     "params": 35, "active": 3, "vision": True, "tags": ["reasoning", "coding", "multilingual"], "iq": 5,
     "moe": True},
    {"id": "qwen3.8-27b", "repo": "unsloth/Qwen3.8-27B-GGUF", "title": "Qwen3.8 27B", "params": 27,
     "vision": True, "tags": ["reasoning", "coding", "multilingual"], "iq": 5},
    {"id": "qwen3-coder-30b", "repo": "unsloth/Qwen3-Coder-30B-A3B-Instruct-GGUF", "title": "Qwen3 Coder 30B-A3B",
     "params": 30, "active": 3, "vision": False, "tags": ["coding"], "iq": 5, "moe": True},
    {"id": "hy-mt3-1.8b", "repo": "tencent/Hy-MT3-1.8B-GGUF", "title": "Hunyuan-MT3 1.8B (translator)",
     "params": 1.8, "vision": False, "tags": ["translation"], "iq": 2},
    {"id": "hy-mt3-7b", "repo": "tencent/Hy-MT3-7B-GGUF", "title": "Hunyuan-MT3 7B (translator)",
     "params": 7, "vision": False, "tags": ["translation"], "iq": 4},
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
                    "sharded": bool(re.search(r"-\d{5}-of-\d{5}\.gguf$", name))})
    return sorted(out, key=lambda f: f["size_bytes"])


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
    for size in (16, 64):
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
            for entry in LLM_CATALOG:
                if _repo_info(entry["repo"]):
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
    jobs = [_download(repo, choice["path"], folder / choice["name"], "llm",
                      f"{repo.split('/')[-1]} · {choice['quant'] or choice['name']}", {"repo": repo})]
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


# ---------------------------------------------------------------------------
# imports from other apps on this computer
# ---------------------------------------------------------------------------

def external_models() -> list[dict[str, Any]]:
    found = []
    home = Path.home()
    for root in (home / ".lmstudio" / "models", home / ".cache" / "lm-studio" / "models"):
        if root.is_dir():
            for file in root.rglob("*.gguf"):
                if "mmproj" not in file.name.lower():
                    found.append({"source": "lmstudio", "name": file.name, "path": str(file),
                                  "size_gb": round(file.stat().st_size / optimizer.GB, 2)})
    ollama = Path(os.environ.get("OLLAMA_MODELS", home / ".ollama" / "models"))
    manifests = ollama / "manifests"
    if manifests.is_dir():
        for manifest in manifests.rglob("*"):
            if not manifest.is_file():
                continue
            try:
                data = json.loads(manifest.read_text("utf-8"))
            except (OSError, ValueError):
                continue
            for layer in data.get("layers", []):
                if layer.get("mediaType") == "application/vnd.ollama.image.model":
                    blob = ollama / "blobs" / layer["digest"].replace(":", "-")
                    if blob.is_file():
                        parts = manifest.relative_to(manifests).parts
                        name = f"{parts[-2]}-{parts[-1]}" if len(parts) >= 2 else manifest.name
                        found.append({"source": "ollama", "name": f"{name}.gguf", "path": str(blob),
                                      "size_gb": round(blob.stat().st_size / optimizer.GB, 2)})
    return found


def import_external(path: str, name: str) -> dict[str, Any]:
    source = Path(path)
    allowed = [p for p in external_models() if p["path"] == str(source)]
    if not allowed:
        raise PermissionError("not an importable model")
    safe = re.sub(r"[^\w.\-]", "_", name)
    target = paths.LLM_DIR / "imported" / (safe if safe.endswith(".gguf") else safe + ".gguf")
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    return {"ok": True, "model_id": f"imported/{target.name}"}
