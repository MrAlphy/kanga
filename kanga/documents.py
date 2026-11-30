"""Turn attachments into text the model can read (PDF, DOCX, ODT, TXT, MD,
CSV, JSON, HTML, source code...). Pure Python - nothing to install."""

from __future__ import annotations

import html
import io
import re
import zipfile
from pathlib import Path

TEXT_EXTS = {".txt", ".md", ".markdown", ".csv", ".tsv", ".json", ".yaml", ".yml", ".xml", ".log",
             ".ini", ".toml", ".py", ".js", ".ts", ".tsx", ".jsx", ".java", ".c", ".cpp", ".h", ".cs",
             ".go", ".rs", ".php", ".rb", ".swift", ".kt", ".sql", ".sh", ".ps1", ".bat", ".css", ".srt"}
MAX_CHARS = 2_000_000


def _strip_xml(xml: str) -> str:
    xml = re.sub(r"</w:p>|</text:p>|<w:br/>|</a:p>", "\n", xml)
    xml = re.sub(r"<w:tab/>", "\t", xml)
    return html.unescape(re.sub(r"<[^>]+>", "", xml))


def extract(name: str, data: bytes) -> str:
    ext = Path(name).suffix.lower()
    if ext == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(data))
        pages = []
        for number, page in enumerate(reader.pages, 1):
            text = (page.extract_text() or "").strip()
            if text:
                pages.append(f"[page {number}]\n{text}")
        return "\n\n".join(pages)[:MAX_CHARS]
    if ext in {".docx", ".pptx", ".xlsx", ".odt", ".odp", ".ods"}:
        with zipfile.ZipFile(io.BytesIO(data)) as bundle:
            names = bundle.namelist()
            if ext == ".docx":
                parts = ["word/document.xml"]
            elif ext == ".pptx":
                parts = sorted(n for n in names if re.match(r"ppt/slides/slide\d+\.xml", n))
            elif ext == ".xlsx":
                parts = ["xl/sharedStrings.xml"]
            else:
                parts = ["content.xml"]
            return "\n".join(_strip_xml(bundle.read(p).decode("utf-8", "replace"))
                             for p in parts if p in names)[:MAX_CHARS]
    if ext in {".html", ".htm"}:
        text = data.decode("utf-8", "replace")
        text = re.sub(r"(?is)<(script|style).*?</\1>", "", text)
        return html.unescape(re.sub(r"<[^>]+>", " ", text))[:MAX_CHARS]
    if ext in TEXT_EXTS or not ext:
        for encoding in ("utf-8", "utf-16", "cp1254", "latin-1"):
            try:
                return data.decode(encoding)[:MAX_CHARS]
            except UnicodeDecodeError:
                continue
    raise ValueError("documents.unsupported")


def chunk(text: str, size: int = 6000, overlap: int = 400) -> list[str]:
    """Split long documents for summarisation passes."""
    chunks, start = [], 0
    while start < len(text):
        end = min(len(text), start + size)
        cut = text.rfind("\n", start + size // 2, end)
        end = cut if cut > start and end < len(text) else end
        chunks.append(text[start:end])
        if end >= len(text):
            break
        start = max(end - overlap, start + 1)
    return chunks
