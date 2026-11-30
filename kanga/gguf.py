"""GGUF header reader: everything the optimizer needs, nothing more.

Reads only the key/value metadata (a few KB to a few MB), never tensors.
"""

from __future__ import annotations

import re
import struct
from pathlib import Path
from typing import Any, BinaryIO

_SCALARS = {
    0: ("<B", 1), 1: ("<b", 1), 2: ("<H", 2), 3: ("<h", 2), 4: ("<I", 4),
    5: ("<i", 4), 6: ("<f", 4), 7: ("<?", 1), 10: ("<Q", 8), 11: ("<q", 8),
    12: ("<d", 8),
}
_STRING, _ARRAY = 8, 9
NON_CHAT_ARCHITECTURES = {"clip", "mmproj", "bert", "nomic-bert", "t5encoder", "whisper",
                          "jina-bert-v2", "xlm-roberta"}

# general.file_type -> label (llama.cpp LLAMA_FTYPE)
FILE_TYPES = {
    0: "F32", 1: "F16", 2: "Q4_0", 3: "Q4_1", 7: "Q8_0", 8: "Q5_0", 9: "Q5_1", 10: "Q2_K",
    11: "Q3_K_S", 12: "Q3_K_M", 13: "Q3_K_L", 14: "Q4_K_S", 15: "Q4_K_M", 16: "Q5_K_S",
    17: "Q5_K_M", 18: "Q6_K", 19: "IQ2_XXS", 20: "IQ2_XS", 21: "Q2_K_S", 22: "IQ3_XS",
    23: "IQ3_XXS", 24: "IQ1_S", 25: "IQ4_NL", 26: "IQ3_S", 27: "IQ3_M", 28: "IQ2_S",
    29: "IQ2_M", 30: "IQ4_XS", 31: "IQ1_M", 32: "BF16", 36: "TQ1_0", 37: "TQ2_0", 38: "MXFP4",
}


class _Eof(Exception):
    pass


def _read(handle: BinaryIO, size: int) -> bytes:
    data = handle.read(size)
    if len(data) < size:
        raise _Eof
    return data


def _string(handle: BinaryIO) -> str:
    (length,) = struct.unpack("<Q", _read(handle, 8))
    if length > 1 << 26:
        raise _Eof
    return _read(handle, length).decode("utf-8", "replace")


def _value(handle: BinaryIO, vtype: int, keep: bool) -> Any:
    if vtype == _STRING:
        return _string(handle)
    if vtype in _SCALARS:
        fmt, size = _SCALARS[vtype]
        return struct.unpack(fmt, _read(handle, size))[0]
    if vtype == _ARRAY:
        (elem,) = struct.unpack("<I", _read(handle, 4))
        (count,) = struct.unpack("<Q", _read(handle, 8))
        if elem == _STRING:
            items = [_string(handle) for _ in range(count)]
            return items if keep else None
        if elem not in _SCALARS:
            raise _Eof
        fmt, size = _SCALARS[elem]
        if not keep or count > 4096:
            handle.seek(count * size, 1)
            return None
        raw = _read(handle, count * size)
        return list(struct.unpack("<" + fmt[1:] * count, raw))
    raise _Eof


def _wanted(key: str) -> bool:
    k = key.lower()
    return (k.startswith("general.") and not k.startswith("general.tags")
            and not k.startswith("general.languages") and "license" not in k
            ) or any(k.endswith(s) for s in (
                ".context_length", ".block_count", ".embedding_length", ".attention.head_count",
                ".attention.head_count_kv", ".attention.key_length", ".attention.value_length",
                ".attention.sliding_window", ".expert_count", ".expert_used_count",
                ".full_attention_interval", ".attention.sliding_window_pattern",
                ".attention.shared_kv_layers", ".ssm.state_size", ".ssm.inner_size",
                "clip.has_vision_encoder", "clip.projector_type"))


def read_raw(path: Path | str | bytes) -> dict[str, Any]:
    """Parse header keys from a file path or from the first bytes of a file."""
    import io

    found: dict[str, Any] = {}
    try:
        source = io.BytesIO(path) if isinstance(path, bytes) else open(path, "rb")  # noqa: SIM115
        with source as handle:
            if _read(handle, 4) != b"GGUF":
                return {}
            (version,) = struct.unpack("<I", _read(handle, 4))
            if version < 2:
                return {}
            (tensors,) = struct.unpack("<Q", _read(handle, 8))
            (kv_count,) = struct.unpack("<Q", _read(handle, 8))
            found["_tensors"] = tensors
            for _ in range(min(kv_count, 100_000)):
                key = _string(handle)
                (vtype,) = struct.unpack("<I", _read(handle, 4))
                if key == "tokenizer.ggml.tokens" and vtype == _ARRAY:
                    # only the vocabulary size matters (output buffer size)
                    pos = handle.tell()
                    _read(handle, 4)
                    (found["_vocab"],) = struct.unpack("<Q", _read(handle, 8))
                    handle.seek(pos)
                keep = _wanted(key)
                value = _value(handle, vtype, keep)
                if keep:
                    found[key] = value
    except (OSError, _Eof, struct.error, ValueError):
        pass
    return found


def _num(value: Any) -> float:
    if isinstance(value, list):  # per-layer arrays (e.g. head_count_kv) -> use the max
        nums = [v for v in value if isinstance(v, (int, float))]
        return float(max(nums)) if nums else 0.0
    return float(value) if isinstance(value, (int, float)) else 0.0


_meta_cache: dict[tuple[str, int, float], dict[str, Any]] = {}  # (path, size of all parts, mtime)


def read_metadata(path: Path | str) -> dict[str, Any]:
    """Normalised metadata: architecture, layers, heads, context, quant, size.
    Cached per file (path, size, mtime): headers are large and USB sticks are slow."""
    try:
        stat = Path(path).stat()
        key = (str(path), total_size(Path(path)), stat.st_mtime)
    except OSError:
        key = None
    if key and key in _meta_cache:
        return dict(_meta_cache[key])
    meta = normalise(read_raw(path))
    if meta:
        try:
            meta["size_bytes"] = total_size(Path(path))
        except OSError:
            meta["size_bytes"] = 0
    if key:
        _meta_cache[key] = dict(meta)
    return meta


def split_parts(path: Path) -> list[Path]:
    """Every part of a split model (name-00001-of-00003.gguf), or just ``path``."""
    match = re.search(r"-\d{5}-of-(\d{5})\.gguf$", path.name)
    if not match:
        return [path]
    stem = path.name[: match.start()]
    return [path.with_name(f"{stem}-{i:05d}-of-{match.group(1)}.gguf") for i in range(1, int(match.group(1)) + 1)]


def complete(path: Path) -> bool:
    """All parts of a (split) model are on the drive."""
    return all(p.is_file() for p in split_parts(path))


def total_size(path: Path) -> int:
    """Size of a model on disk; for split models the sum of every part,
    since llama.cpp loads them together."""
    return sum(p.stat().st_size for p in split_parts(path) if p.exists())


# Architectures whose sliding-window layers interleave with full-attention
# layers in a fixed ratio when the GGUF has no explicit pattern.
_SWA_FULL_SHARE = {"gemma2": 0.5, "gpt-oss": 0.5, "cohere2": 0.25, "gemma3": 1 / 6, "gemma3n": 1 / 6}


def _attention_layout(raw: dict[str, Any], arch: str, layers: int) -> tuple[int, int]:
    """(layers keeping the full context, layers keeping only a sliding window)."""
    def a(suffix: str) -> Any:
        return raw.get(f"{arch}.{suffix}")

    interval = _num(a("full_attention_interval"))
    pattern = a("attention.sliding_window_pattern")
    window = _num(a("attention.sliding_window"))
    if interval:  # hybrid SSM/linear-attention models (Qwen3-Next, Qwen3.5...)
        full, swa = int(-(-layers // interval)), 0
    elif isinstance(pattern, list) and pattern:
        swa = sum(1 for p in pattern if p)
        full = len(pattern) - swa
    elif isinstance(pattern, (int, float)) and pattern > 1:
        full = int(layers // pattern)
        swa = layers - full
    elif window and arch in _SWA_FULL_SHARE:
        full = max(1, round(layers * _SWA_FULL_SHARE[arch]))
        swa = layers - full
    else:
        full, swa = layers, 0
    shared = _num(a("attention.shared_kv_layers"))
    if shared and layers:
        keep = max(layers - shared, 1) / layers
        full, swa = max(1, round(full * keep)), round(swa * keep)
    return full, swa


def normalise(raw: dict[str, Any]) -> dict[str, Any]:
    if not raw:
        return {}
    arch = str(raw.get("general.architecture", ""))

    def a(suffix: str) -> Any:
        return raw.get(f"{arch}.{suffix}")

    heads = _num(a("attention.head_count"))
    embd = _num(a("embedding_length"))
    key_len = _num(a("attention.key_length")) or (embd / heads if heads else 0)
    value_len = _num(a("attention.value_length")) or key_len
    meta = {
        "architecture": arch,
        "name": str(raw.get("general.name", "") or ""),
        "basename": str(raw.get("general.basename", "") or ""),
        "size_label": str(raw.get("general.size_label", "") or ""),
        "parameters": int(_num(raw.get("general.parameter_count"))),
        "quant": FILE_TYPES.get(int(_num(raw.get("general.file_type"))), "")
                 if "general.file_type" in raw else "",
        "context_length": int(_num(a("context_length"))),
        "layers": int(_num(a("block_count"))),
        "embedding": int(embd),
        "heads": int(heads),
        "kv_heads": int(_num(a("attention.head_count_kv")) or heads),
        "key_length": int(key_len),
        "value_length": int(value_len),
        "sliding_window": int(_num(a("attention.sliding_window"))),
        "experts": int(_num(a("expert_count"))),
        "experts_used": int(_num(a("expert_used_count"))),
        "vision_projector": bool(raw.get("clip.has_vision_encoder")) or arch == "clip",
        "vocab": int(raw.get("_vocab") or 0),
    }
    meta["kv_full_layers"], meta["kv_swa_layers"] = _attention_layout(raw, arch, meta["layers"])
    meta["hybrid"] = bool(_num(a("full_attention_interval")) or _num(a("ssm.state_size")))
    return meta


AUX_NAME_HINTS = ("mmproj", "projector", "mtp-", "-mtp", "draft", "eagle", "-assistant", "imatrix")


def is_auxiliary_name(name: str) -> bool:
    """Files that ship next to a model but are not chat models: vision
    projectors, multi-token-prediction / draft heads, importance matrices."""
    lowered = name.lower()
    return lowered.startswith("mtp") or any(hint in lowered for hint in AUX_NAME_HINTS)


def is_chat_model(path: Path | str, meta: dict[str, Any] | None = None) -> bool:
    if is_auxiliary_name(Path(path).name):
        return False
    meta = read_metadata(path) if meta is None else meta
    arch = str(meta.get("architecture", "")).lower() if meta else ""
    if not arch or arch in NON_CHAT_ARCHITECTURES:
        return False
    return not arch.endswith(("-assistant", "-mtp", "-draft", "eagle", "eagle3"))


def is_projector(path: Path | str) -> bool:
    name = Path(path).name.lower()
    if "mmproj" in name:
        return True
    meta = read_metadata(path)
    return bool(meta.get("vision_projector")) or meta.get("architecture") == "clip"
