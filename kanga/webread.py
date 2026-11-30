"""Reading the web without a browser window.

Most pages carry their text in the HTML itself, so a plain HTTPS request plus a
careful extraction is faster and far more reliable than driving Chromium -
especially from a USB stick, where the browser takes a while to start. The
visible browser stays for what really needs it: clicking, typing and pages
that only render with JavaScript.

:func:`research` is the agent's workhorse: search, read the best pages in
parallel and keep the passages that answer the question - one tool call that
even small local models use well.
"""

from __future__ import annotations

import concurrent.futures
import html
import re
import urllib.parse
from html.parser import HTMLParser
from typing import Any

import requests

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
SKIP_TAGS = {"script", "style", "noscript", "svg", "nav", "footer", "header", "aside", "form", "button", "iframe",
             "template", "select", "option"}
BLOCK_TAGS = {"p", "div", "section", "article", "main", "li", "ul", "ol", "table", "tr", "br", "h1", "h2", "h3",
              "h4", "h5", "h6", "blockquote", "pre", "dd", "dt", "figcaption"}
MAX_PAGE = 4 * 1024 * 1024  # bytes read from one page
SKIP_HOSTS = ("youtube.com", "youtu.be", "facebook.com", "instagram.com", "tiktok.com", "x.com", "twitter.com",
              "pinterest.", "linkedin.com")


class _Extractor(HTMLParser):
    """Visible text (with paragraph breaks), the title and the links of a page."""

    def __init__(self, base: str) -> None:
        super().__init__(convert_charrefs=True)
        self.base = base
        self.skip = 0
        self.parts: list[str] = []
        self.title = ""
        self.in_title = False
        self.links: list[tuple[str, str]] = []
        self.href: str | None = None
        self.anchor: list[str] = []
        self.main_depth = 0
        self.main_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in SKIP_TAGS:
            self.skip += 1
        elif tag == "title":
            self.in_title = True
        elif tag in {"main", "article"}:
            self.main_depth += 1
        elif tag == "a":
            href = dict(attrs).get("href")
            if href and not href.startswith(("#", "javascript:", "mailto:")):
                self.href, self.anchor = urllib.parse.urljoin(self.base, href), []
        if tag in BLOCK_TAGS:
            self._add("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in SKIP_TAGS and self.skip:
            self.skip -= 1
        elif tag == "title":
            self.in_title = False
        elif tag in {"main", "article"} and self.main_depth:
            self.main_depth -= 1
        elif tag == "a" and self.href:
            text = " ".join("".join(self.anchor).split())
            if text and len(self.links) < 80:
                self.links.append((text[:80], self.href))
            self.href = None
        if tag in BLOCK_TAGS:
            self._add("\n")

    def handle_data(self, data: str) -> None:
        if self.in_title:
            self.title += data
            return
        if self.skip:
            return
        if self.href is not None:
            self.anchor.append(data)
        self._add(data)

    def _add(self, text: str) -> None:
        self.parts.append(text)
        if self.main_depth:
            self.main_parts.append(text)


def _clean(text: str) -> str:
    text = re.sub(r"[ \t\xa0]+", " ", text)
    lines = [line.strip() for line in text.split("\n")]
    out, blank = [], False
    for line in lines:
        if not line:
            if not blank and out:
                out.append("")
            blank = True
            continue
        out.append(line)
        blank = False
    return "\n".join(out).strip()


def fetch(url: str, timeout: float = 20) -> dict[str, Any]:
    """Download a page and return {url, title, text, links}. Raises on HTTP errors."""
    if not re.match(r"^https?://", url):
        url = "https://" + url
    # stream: decide from the headers first, so a link to a video or an ISO is never downloaded
    response = requests.get(url, timeout=timeout, headers={"User-Agent": UA, "Accept-Language": "en,tr;q=0.8,*;q=0.5"},
                            allow_redirects=True, stream=True)
    response.raise_for_status()
    kind = response.headers.get("content-type", "")
    if "html" not in kind and "xml" not in kind and not kind.startswith("text/") and "json" not in kind:
        response.close()
        raise ValueError(f"not a web page ({kind or 'unknown type'})")
    body = b""
    for block in response.iter_content(65536):
        body += block
        if len(body) > MAX_PAGE:
            break
    response.close()
    response._content = body  # let .text decode what was read
    if "html" not in kind and "xml" not in kind:
        return {"url": response.url, "title": url, "text": response.text[:20000], "links": []}
    if not response.encoding or response.encoding.lower() == "iso-8859-1":
        response.encoding = response.apparent_encoding or "utf-8"
    parser = _Extractor(response.url)
    try:
        parser.feed(response.text)
    except Exception:  # noqa: BLE001 - broken HTML still yields what was parsed
        pass
    main = _clean("".join(parser.main_parts))
    text = main if len(main) > 600 else _clean("".join(parser.parts))
    return {"url": response.url, "title": _clean(html.unescape(parser.title))[:200], "text": text,
            "links": [{"text": t, "url": u} for t, u in parser.links]}


def _terms(text: str) -> set[str]:
    """Word stems (first 5 letters), so "doğdu" and "doğum", "running" and "runner" meet."""
    text = text.replace("İ", "i").replace("I", "ı").lower()
    return {w[:5] for w in re.findall(r"\w+", text) if len(w) > 2}


def best_passages(text: str, question: str, limit: int) -> str:
    """The paragraphs that share the most words with the question, in page order."""
    paragraphs = [p for p in re.split(r"\n\s*\n|\n", text) if len(p.strip()) > 40]
    if not paragraphs:
        return text[:limit]
    wanted = _terms(question)
    scored = sorted(range(len(paragraphs)),
                    key=lambda i: (-len(wanted & _terms(paragraphs[i])), i))
    chosen, used = set(), 0
    for index in scored:
        if used + len(paragraphs[index]) > limit and chosen:
            continue
        chosen.add(index)
        used += len(paragraphs[index])
        if used >= limit:
            break
    return "\n".join(paragraphs[i] for i in sorted(chosen))[:limit]


def research(question: str, search: Any, pages: int = 3, per_page: int = 1800) -> str:
    """Search, read the top results in parallel and return the relevant passages with sources."""
    results = search(question)
    urls: list[tuple[str, str, str]] = []
    for block in results.split("\n- "):
        lines = [line.strip("- ").strip() for line in block.strip().splitlines() if line.strip()]
        if len(lines) >= 2 and lines[1].startswith("http") and not any(h in lines[1] for h in SKIP_HOSTS):
            urls.append((lines[0], lines[1], lines[2] if len(lines) > 2 else ""))
    if not urls:
        return f"No useful search results for: {question}\n{results[:1500]}"
    wanted = _terms(question)
    read: dict[int, tuple[str, str, str, float]] = {}
    candidates = urls[:pages + 2]
    pool = concurrent.futures.ThreadPoolExecutor(max_workers=len(candidates))
    futures = {pool.submit(fetch, url, 15): rank for rank, (_, url, _) in enumerate(candidates)}
    try:
        for future in concurrent.futures.as_completed(futures, timeout=35):
            rank = futures[future]
            title, url, snippet = candidates[rank]
            try:
                text = best_passages(future.result()["text"], question, per_page)
            except Exception:  # noqa: BLE001 - a failing site just drops out
                text = snippet
            relevance = len(wanted & _terms(text)) / max(len(wanted), 1)
            if text.strip():
                read[rank] = (title, url, text.strip(), relevance)
    except concurrent.futures.TimeoutError:
        pass  # use whatever arrived in time
    pool.shutdown(wait=False, cancel_futures=True)  # slow sites must not hold the answer back
    # keep the search ranking, but drop pages that turned out to be off-topic
    ordered = [read[r] for r in sorted(read)]
    best = max((r[3] for r in ordered), default=0)
    kept = [r for r in ordered if r[3] >= best * 0.5][:pages]
    if not kept:
        return "Could not read any of the results. Snippets:\n" + "\n".join(f"- {t}: {s} ({u})" for t, u, s in urls[:5])
    shown = {u for _, u, _, _ in kept}
    more = [f"- {page_title(t)} - {u}" for t, u, _ in urls if u not in shown][:6]
    out = "Sources:\n\n" + "\n\n".join(f"[{i + 1}] {page_title(t)} - {u}\n{x}" for i, (t, u, x, _) in enumerate(kept))
    if more:
        out += "\n\nOther results (read one with read_url if the sources above are not enough):\n" + "\n".join(more)
    return out


def page_title(title: str) -> str:
    return re.sub(r"\s+", " ", title).strip()[:120]
