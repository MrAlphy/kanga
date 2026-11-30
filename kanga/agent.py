"""Local AI agent: the model picks tools by itself (OpenAI-style function
calling through llama.cpp), sees the results and keeps going until it can
answer. Everything runs on this computer; the only network access is the web
itself (search and pages in the shared browser).
"""

from __future__ import annotations

import ast
import html
import json
import operator
import re
import time
import urllib.parse
from collections.abc import Callable, Iterator
from typing import Any

import requests

from . import browser, store
from .engines import llm

MAX_STEPS = 10
RESULT_LIMIT = 7000

SYSTEM = (
    "You are Kanga Agent, a capable assistant that works by using tools. Think about which tool gets you "
    "closer to the goal, call it, read the result, and repeat. Prefer web_search to find sources, then "
    "open_page to read the best one. Only state facts that appear in tool results - never guess dates, "
    "numbers or versions; if a page does not show something, open another page or say you could not "
    "confirm it. Cite the URLs you used. When you have enough information, answer clearly in Markdown, "
    "in the language the user wrote in, without calling more tools. Safety rules: never enter passwords, payment or "
    "personal data; never buy, sign up, post or send anything - tell the user to do those steps "
    "themselves in the browser. Current date: {date}."
)


def _tool(name: str, description: str, properties: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {"type": "function", "function": {"name": name, "description": description,
                                             "parameters": {"type": "object", "properties": properties,
                                                            "required": required}}}


TOOLS = [
    _tool("web_search", "Search the web. Returns titles, URLs and snippets.",
          {"query": {"type": "string", "description": "search terms"}}, ["query"]),
    _tool("open_page", "Open a URL in the shared browser and return its readable text and links.",
          {"url": {"type": "string"}}, ["url"]),
    _tool("read_page", "Read the text of the page currently open in the browser.", {}, []),
    _tool("click", "Click a link or button on the current page by its visible text.",
          {"text": {"type": "string", "description": "visible text of the link/button"}}, ["text"]),
    _tool("type_text", "Type into a field on the current page (search boxes, forms). Never for passwords.",
          {"field": {"type": "string", "description": "label, placeholder or name of the field"},
           "text": {"type": "string"}, "submit": {"type": "boolean", "description": "press Enter afterwards"}},
          ["field", "text"]),
    _tool("go_back", "Go back to the previous page in the browser.", {}, []),
    _tool("generate_image", "Create an image from an English description; it is saved to the gallery.",
          {"prompt": {"type": "string"}}, ["prompt"]),
    _tool("save_note", "Save a Markdown note/document to the user's gallery.",
          {"title": {"type": "string"}, "text": {"type": "string"}}, ["title", "text"]),
    _tool("calculator", "Evaluate an arithmetic expression exactly, e.g. (1250*0.18)+99.",
          {"expression": {"type": "string"}}, ["expression"]),
    _tool("current_time", "Get the current local date and time.", {}, []),
]


# ---------------------------------------------------------------------------
# tool implementations
# ---------------------------------------------------------------------------

def web_search(query: str) -> str:
    response = requests.post("https://html.duckduckgo.com/html/", data={"q": query}, timeout=20,
                             headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Kanga"})
    response.raise_for_status()
    results = []
    blocks = re.findall(r'class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>.*?class="result__snippet"[^>]*>(.*?)</a>',
                        response.text, re.S)
    for href, title, snippet in blocks[:8]:
        if "uddg=" in href:
            href = urllib.parse.unquote(urllib.parse.parse_qs(urllib.parse.urlparse(href).query).get("uddg", [href])[0])
        strip = lambda s: html.unescape(re.sub(r"<[^>]+>", "", s)).strip()  # noqa: E731
        results.append(f"- {strip(title)}\n  {href}\n  {strip(snippet)}")
    return "\n".join(results) or "No results."


def _page(result: dict[str, Any]) -> str:
    links = "\n".join(f"- [{link['text']}]({link['url']})" for link in result.get("links", [])[:25])
    return f"URL: {result['url']}\nTITLE: {result['title']}\n\n{result['text']}\n\nLINKS:\n{links}"


_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.Pow: operator.pow, ast.Mod: operator.mod, ast.FloorDiv: operator.floordiv,
        ast.USub: operator.neg, ast.UAdd: operator.pos}


def calculator(expression: str) -> str:
    def evaluate(node: ast.AST) -> float:
        if isinstance(node, ast.Expression):
            return evaluate(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
            if isinstance(node.op, ast.Pow) and abs(evaluate(node.right)) > 100:
                raise ValueError("exponent too large")
            return _OPS[type(node.op)](evaluate(node.left), evaluate(node.right))
        if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
            return _OPS[type(node.op)](evaluate(node.operand))
        raise ValueError("only arithmetic is allowed")

    value = evaluate(ast.parse(expression.replace("^", "**").replace(",", "."), mode="eval"))
    return str(round(value, 10))


def generate_image(prompt: str) -> str:
    from . import hub  # late import: heavy modules
    from .engines import gpu, image

    packs = [p for p in hub.image_pack_status() if p["installed"]]
    if not packs:
        return "No image model is installed."
    gpu.make_room_for("image")
    result = image.submit({"prompt": prompt, "width": 1024, "height": 1024, "seed": -1,
                           "model": {"recipe": packs[0]["recipe"], "models": packs[0]["models"]}})
    if not result.get("ok"):
        return f"Image generation failed: {result.get('detail') or result.get('reason')}"
    job_id = result["job"]["id"]
    for _ in range(600):
        data = image.job(job_id)
        if data.get("status") == "completed":
            pngs = image.decode_images(data.get("result") or {})
            ids = [store.add_item("image", {"image.png": png}, {"title": prompt[:80], "prompt": prompt,
                                                                 "final_prompt": prompt, "by": "agent"})["id"]
                   for png in pngs]
            return "Image created: " + ", ".join(f"![{prompt[:40]}](/api/gallery/{i}/file/image.png)" for i in ids)
        if data.get("status") in {"failed", "cancelled", "missing"}:
            return f"Image generation failed: {data.get('error')}"
        time.sleep(1)
    return "Image generation timed out."


def save_note(title: str, text: str) -> str:
    item = store.add_item("document", {"document.md": text.encode("utf-8")}, {"title": title, "by": "agent"})
    return f"Saved to the gallery as '{title}' (id {item['id']})."


HANDLERS: dict[str, Callable[..., str]] = {
    "web_search": lambda query: web_search(query),
    "open_page": lambda url: _page(browser.goto(url)),
    "read_page": lambda: _page(browser.read()),
    "click": lambda text: _page(browser.click(text)),
    "type_text": lambda field, text, submit=False: _page(browser.type_text(field, text, bool(submit))),
    "go_back": lambda: _page(browser.back()),
    "generate_image": lambda prompt: generate_image(prompt),
    "save_note": lambda title, text: save_note(title, text),
    "calculator": lambda expression: calculator(expression),
    "current_time": lambda: time.strftime("%A %Y-%m-%d %H:%M"),
}
NEEDS_BROWSER = {"open_page", "read_page", "click", "type_text", "go_back"}


def execute(name: str, arguments: dict[str, Any]) -> str:
    handler = HANDLERS.get(name)
    if handler is None:
        return f"Unknown tool '{name}'."
    if name in NEEDS_BROWSER and not browser.available():
        return "The browser is not installed on this drive."
    try:
        return str(handler(**arguments))[:RESULT_LIMIT]
    except TypeError as exc:
        return f"Bad arguments for {name}: {exc}"
    except Exception as exc:  # noqa: BLE001 - errors are information for the model
        return f"{type(exc).__name__}: {exc}"[:600]


# ---------------------------------------------------------------------------
# the loop
# ---------------------------------------------------------------------------

def _summary(name: str, args: dict[str, Any]) -> str:
    if name == "web_search":
        return args.get("query", "")
    if name == "open_page":
        return args.get("url", "")
    if name in {"click"}:
        return args.get("text", "")
    if name == "type_text":
        return f"{args.get('field', '')}: {args.get('text', '')}"
    if name in {"generate_image"}:
        return args.get("prompt", "")[:80]
    if name == "calculator":
        return args.get("expression", "")
    return ""


def run(messages: list[dict[str, Any]], options: dict[str, Any] | None = None) -> Iterator[dict[str, Any]]:
    """Yield {"step": ...}, {"result": ...} events and finally {"answer": str, "steps": [...]}."""
    convo = [{"role": "system", "content": SYSTEM.format(date=time.strftime("%Y-%m-%d"))}]
    convo += [m for m in messages if m["role"] != "system"]
    steps: list[dict[str, Any]] = []
    for _ in range(MAX_STEPS):
        reply = llm.chat_tools(convo, TOOLS, temperature=(options or {}).get("temperature", 0.3))
        calls = reply.get("tool_calls") or []
        if not calls:
            yield {"answer": reply.get("content") or "", "steps": steps}
            return
        convo.append({"role": "assistant", "content": reply.get("content") or "", "tool_calls": calls})
        for call in calls:
            name = call.get("function", {}).get("name", "")
            try:
                args = json.loads(call.get("function", {}).get("arguments") or "{}")
            except ValueError:
                args = {}
            step = {"tool": name, "detail": _summary(name, args)}
            yield {"step": step}
            result = execute(name, args if isinstance(args, dict) else {})
            step["ok"] = not result.startswith(("Unknown tool", "Bad arguments", "The browser is not"))
            steps.append(step)
            yield {"result": {"tool": name, "preview": result[:240]}}
            convo.append({"role": "tool", "tool_call_id": call.get("id", name), "content": result})
    # out of steps: ask for the best answer with what we have
    convo.append({"role": "user", "content": "Stop using tools now and give your best final answer."})
    final = llm.complete(convo, temperature=0.3)
    yield {"answer": final, "steps": steps}
