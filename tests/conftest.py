import os
import struct
import tempfile
from pathlib import Path

# Every test run gets its own fake drive, created before kanga is imported.
ROOT = Path(tempfile.mkdtemp(prefix="kanga-test-"))
os.environ["KANGA_ROOT"] = str(ROOT)


def _s(text: str) -> bytes:
    raw = text.encode()
    return struct.pack("<Q", len(raw)) + raw


def kv_string(key: str, value: str) -> bytes:
    return _s(key) + struct.pack("<I", 8) + _s(value)


def kv_u32(key: str, value: int) -> bytes:
    return _s(key) + struct.pack("<I", 4) + struct.pack("<I", value)


def kv_bool_array(key: str, values: list[bool]) -> bytes:
    return _s(key) + struct.pack("<I", 9) + struct.pack("<I", 7) + struct.pack("<Q", len(values)) + bytes(int(v) for v in values)


def kv_tokens(count: int) -> bytes:
    body = b"".join(_s(f"t{i}") for i in range(count))
    return _s("tokenizer.ggml.tokens") + struct.pack("<I", 9) + struct.pack("<I", 8) + struct.pack("<Q", count) + body


def gguf_bytes(arch: str, extra: list[bytes] | None = None, layers: int = 32, ctx: int = 32768,
               heads: int = 32, kv_heads: int = 8, embd: int = 4096) -> bytes:
    kvs = [
        kv_string("general.architecture", arch),
        kv_string("general.name", f"Test {arch}"),
        kv_u32(f"{arch}.context_length", ctx),
        kv_u32(f"{arch}.block_count", layers),
        kv_u32(f"{arch}.embedding_length", embd),
        kv_u32(f"{arch}.attention.head_count", heads),
        kv_u32(f"{arch}.attention.head_count_kv", kv_heads),
        kv_tokens(10),
        *(extra or []),
    ]
    return b"GGUF" + struct.pack("<I", 3) + struct.pack("<Q", 0) + struct.pack("<Q", len(kvs)) + b"".join(kvs)


def write_gguf(path: Path, arch: str, pad: int = 0, **kwargs) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(gguf_bytes(arch, **kwargs) + b"\0" * pad)
    return path
