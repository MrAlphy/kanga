"""Local AI agent: the model picks tools by itself (OpenAI-style function
calling through llama.cpp), sees the results and keeps going until it can
answer. Everything runs on this computer; the only network access is the web
itself (search and pages in the shared browser).
"""

from __future__ import annotations

import ast
import base64
import html
import json
import operator
import re
import time
import urllib.parse
from collections.abc import Callable, Iterator
from typing import Any

import requests

from . import browser, settings, store
from .engines import llm

MAX_STEPS = 10
RESULT_LIMIT = 7000

SYSTEM = (
    "You are Kanga Agent, a capable assistant running on the user's own computer from a USB drive. You work "
    "by calling tools: pick the tool that gets you closer to the goal, read its result, repeat, then answer.\n"
    "- Facts from the web: web_search, then open_page on a URL from the results (never invent URLs; if a site "
    "fails, try another result). Only state facts that appear in tool results and cite the URLs you used.\n"
    "- Weather: the weather tool. Maths: calculator. Date/time: current_time.\n"
    "- Images: generate_image with a detailed English prompt. Videos: make_video. Spoken audio: speak.\n"
    "- The user's own files: search_gallery. This computer and the AI models: system_info.\n"
    "- When a request is missing details that really matter (e.g. a video without a topic), you MUST call the "
    "ask_user tool with up to 4 short questions, each with 2-5 concrete options - never ask questions in plain "
    "text. If the user said to decide yourself, or gave enough to go on (a topic is enough for a video), choose "
    "sensible defaults and act without asking.\n"
    "Answer in Markdown, in the language the user wrote in. The final message is only the answer for the user "
    "- no notes about your process. Keep links to created images, videos and audio exactly as the tools return "
    "them so they display inline.\n"
    "Safety: never enter passwords, payment or personal data; never buy, sign up, post or send anything - tell "
    "the user to do those steps in the browser themselves. Current date: {date}."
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
    _tool("weather", "Current weather and a 3-day forecast for a city (reliable; use this for any weather question).",
          {"city": {"type": "string", "description": "city name, e.g. Istanbul"}}, ["city"]),
    _tool("calculator", "Evaluate an arithmetic expression exactly, e.g. (1250*0.18)+99.",
          {"expression": {"type": "string"}}, ["expression"]),
    _tool("current_time", "Get the current local date and time.", {}, []),
    _tool("make_video", "Make a narrated short video with subtitles (script, voice, footage, music) and save it "
                        "to the gallery. Takes a few minutes.",
          {"subject": {"type": "string", "description": "what the video is about"},
           "script": {"type": "string", "description": "exact narration, if the user gave one"},
           "aspect": {"type": "string", "enum": ["9:16", "16:9", "1:1"],
                      "description": "9:16 for Reels/TikTok/Shorts, 16:9 for YouTube"},
           "length": {"type": "string", "enum": ["short", "medium", "long"],
                      "description": "about 20 s, 45 s or 90 s"},
           "source": {"type": "string", "enum": ["auto", "ai", "pexels", "pixabay", "gallery"],
                      "description": "footage: auto = stock video when available, else AI images"},
           "language": {"type": "string", "description": "narration language code, e.g. en, tr, de"}},
          ["subject"]),
    _tool("ask_user", "Ask the user a few multiple-choice questions when important details are missing. "
                      "Ends your turn; the answers arrive as the next message.",
          {"intro": {"type": "string", "description": "one short sentence shown above the questions"},
           "questions": {"type": "array", "maxItems": 4, "items": {
               "type": "object", "properties": {
                   "id": {"type": "string"}, "question": {"type": "string"},
                   "options": {"type": "array", "items": {"type": "string"}, "maxItems": 6}},
               "required": ["question", "options"]}}},
          ["questions"]),
    _tool("speak", "Read a text aloud with the local voice and save the audio to the gallery.",
          {"text": {"type": "string"}}, ["text"]),
    _tool("search_gallery", "Search the user's gallery (images, videos, audio, documents, transcripts).",
          {"query": {"type": "string"},
           "kind": {"type": "string", "enum": ["", "image", "video", "audio", "document", "transcript"]}},
          ["query"]),
    _tool("system_info", "This computer's hardware, the AI model in use and the installed models.", {}, []),
]
SPECIAL = {"make_video", "ask_user"}  # handled inside run(), they stream progress / end the turn


# ---------------------------------------------------------------------------
# tool implementations
# ---------------------------------------------------------------------------

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"


def _strip(text: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", text)).strip()


def _unwrap(href: str) -> str:
    href = html.unescape(href)
    if href.startswith("//"):
        href = "https:" + href
    query = urllib.parse.parse_qs(urllib.parse.urlparse(href).query)
    if "uddg" in query:  # DuckDuckGo redirect
        return query["uddg"][0]
    if "bing.com/ck/" in href and query.get("u", [""])[0].startswith("a1"):  # Bing redirect
        encoded = query["u"][0][2:]
        try:
            return base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)).decode("utf-8")
        except ValueError:
            return href
    return href


def _ddg_html(query: str) -> list[tuple[str, str, str]]:
    text = requests.post("https://html.duckduckgo.com/html/", data={"q": query}, timeout=20,
                         headers={"User-Agent": UA}).text
    return re.findall(r'class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>.*?class="result__snippet"[^>]*>(.*?)</a>',
                      text, re.S)


def _ddg_lite(query: str) -> list[tuple[str, str, str]]:
    text = requests.get("https://lite.duckduckgo.com/lite/", params={"q": query}, timeout=20,
                        headers={"User-Agent": UA}).text
    return re.findall(r"href=\"([^\"]+)\" class='result-link'>(.*?)</a>.*?class='result-snippet'>(.*?)</td>", text, re.S)


def _bing(query: str) -> list[tuple[str, str, str]]:
    text = requests.get("https://www.bing.com/search", params={"q": query}, timeout=20,
                        headers={"User-Agent": UA}).text
    found = []
    for block in text.split('class="b_algo"')[1:]:
        link = re.search(r'<h2[^>]*>\s*<a[^>]*href="([^"]+)"[^>]*>(.*?)</a>', block, re.S)
        snippet = re.search(r"<p[^>]*>(.*?)</p>", block, re.S)
        if link:
            found.append((link.group(1), link.group(2), snippet.group(1) if snippet else ""))
    return found


def web_search(query: str) -> str:
    """DuckDuckGo, then DuckDuckGo Lite, then Bing - whichever answers first."""
    for engine in (_ddg_html, _ddg_lite, _bing):
        try:
            hits = engine(query)
        except requests.RequestException:
            continue
        results = [f"- {_strip(title)}\n  {_unwrap(href)}\n  {_strip(snippet)}" for href, title, snippet in hits[:8]]
        if results:
            return "\n".join(results)
    return "Search is unavailable right now. Open a site you know from earlier results, or try again later."


WEATHER_CODES = {0: "clear", 1: "mainly clear", 2: "partly cloudy", 3: "overcast", 45: "fog", 48: "fog",
                 51: "light drizzle", 53: "drizzle", 55: "dense drizzle", 61: "light rain", 63: "rain",
                 65: "heavy rain", 66: "freezing rain", 67: "freezing rain", 71: "light snow", 73: "snow",
                 75: "heavy snow", 77: "snow grains", 80: "rain showers", 81: "rain showers",
                 82: "violent rain showers", 85: "snow showers", 86: "snow showers", 95: "thunderstorm",
                 96: "thunderstorm with hail", 99: "thunderstorm with hail"}


def weather(city: str) -> str:
    """Open-Meteo: free, no key, no account."""
    geo = requests.get("https://geocoding-api.open-meteo.com/v1/search",
                       params={"name": city, "count": 1, "format": "json"}, timeout=20).json()
    if not geo.get("results"):
        return f"No place called '{city}' was found."
    place = geo["results"][0]
    data = requests.get("https://api.open-meteo.com/v1/forecast", timeout=20, params={
        "latitude": place["latitude"], "longitude": place["longitude"], "timezone": "auto", "forecast_days": 3,
        "current": "temperature_2m,apparent_temperature,relative_humidity_2m,precipitation,weather_code,wind_speed_10m",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
    }).json()
    now = data["current"]
    lines = [f"{place['name']}, {place.get('country', '')} - now ({now['time']} local): "
             f"{WEATHER_CODES.get(now['weather_code'], 'code ' + str(now['weather_code']))}, "
             f"{now['temperature_2m']} °C (feels {now['apparent_temperature']} °C), humidity "
             f"{now['relative_humidity_2m']} %, wind {now['wind_speed_10m']} km/h, precipitation {now['precipitation']} mm"]
    daily = data["daily"]
    for i, day in enumerate(daily["time"]):
        lines.append(f"{day}: {WEATHER_CODES.get(daily['weather_code'][i], '')}, {daily['temperature_2m_min'][i]}"
                     f"-{daily['temperature_2m_max'][i]} °C, rain chance {daily['precipitation_probability_max'][i]} %")
    lines.append("Source: Open-Meteo (https://open-meteo.com)")
    return "\n".join(lines)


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
    from . import providers

    images = providers.image(prompt, 1024, 1024)
    ids = [providers.save_image(png, prompt, by="agent")["id"] for png in images]
    return "Image created: " + ", ".join(f"![{prompt[:40]}](/api/gallery/{i}/file/image.png)" for i in ids)


def speak(text: str) -> str:
    from . import providers

    wav = providers.tts(text[:5000])
    item = store.add_item("audio", {"speech.wav": wav}, {"title": text[:80], "text": text, "by": "agent"})
    return f"Audio saved to the gallery: ![audio](/api/gallery/{item['id']}/file/speech.wav)"


def search_gallery(query: str, kind: str = "") -> str:
    items = [i for i in store.list_items(kind, query) if not i.get("locked")][:12]
    if not items:
        return "Nothing in the gallery matches."
    lines = []
    for item in items:
        files = item.get("files", [])
        main = next((f for f in files if f.endswith((".png", ".jpg", ".mp4", ".wav", ".md", ".txt"))), "")
        lines.append(f"- [{item.get('kind')}] {item.get('title', '')[:70]} - {time.strftime('%Y-%m-%d', time.localtime(item.get('created', 0)))}"
                     + (f" - /api/gallery/{item['id']}/file/{main}" if main else ""))
    return "\n".join(lines)


def system_info() -> str:
    from . import hardware
    from .engines import llm as engine

    hw = hardware.snapshot()
    gpus = ", ".join(f"{g.name} ({g.vram_gb:.0f} GB)" for g in hw.gpus) or "none"
    state = engine.state()
    models = [m["id"].split("/")[-1] for m in engine.local_models()][:12]
    plan = state.get("plan") or {}
    return (f"CPU: {hw.cpu} ({hw.cpu_threads} threads). RAM: {hw.ram_total_gb:.0f} GB. GPU: {gpus}.\n"
            f"Model in use: {(state.get('model') or 'none').split('/')[-1]}"
            + (f", context {plan.get('ctx')} tokens, KV cache {plan.get('cache_type')}" if plan else "")
            + f".\nInstalled chat models: {', '.join(models) or 'none'}.")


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
    "weather": lambda city: weather(city),
    "calculator": lambda expression: calculator(expression),
    "current_time": lambda: time.strftime("%A %Y-%m-%d %H:%M"),
    "speak": lambda text: speak(text),
    "search_gallery": lambda query, kind="": search_gallery(query, kind),
    "system_info": lambda: system_info(),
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
    if name == "weather":
        return args.get("city", "")
    if name in {"make_video", "search_gallery"}:
        return str(args.get("subject") or args.get("query") or "")[:80]
    if name == "speak":
        return str(args.get("text", ""))[:60]
    return ""


URL_RE = re.compile(r"https?://[^\s<>\"')\]]+")


def _host(url: str) -> str:
    host = urllib.parse.urlparse(url if "://" in url else "https://" + url).netloc.lower()
    return host[4:] if host.startswith("www.") else host


def _hosts_in(text: str) -> set[str]:
    return {_host(u) for u in URL_RE.findall(text or "")}


LENGTH_PARAGRAPHS = {"short": 1, "medium": 2, "long": 4}


def _video(args: dict[str, Any], language: str) -> Iterator[dict[str, Any]]:
    """Run make_video, streaming progress. Yields {"progress"} and finally {"text"}."""
    from . import video

    if not video.available():
        yield {"text": "Video is not available: ffmpeg is missing on this drive."}
        return
    options = {"subject": str(args.get("subject") or "")[:500], "script": str(args.get("script") or ""),
               "aspect": args.get("aspect") or "9:16", "source": args.get("source") or "auto",
               "paragraphs": LENGTH_PARAGRAPHS.get(str(args.get("length")), 1),
               "language": str(args.get("language") or language or "")[:8]}
    saved = settings.load().get("video_defaults") or {}
    options = {**{k: v for k, v in saved.items() if k in video.DEFAULTS}, **options}
    try:
        job = video.start(options)
    except video.VideoError as exc:
        yield {"text": f"Video failed to start: {exc}"}
        return
    last = None
    while True:
        data = video.job(job["id"])
        marker = (data.get("stage"), int(data.get("percent") or 0))
        if marker != last:
            last = marker
            yield {"progress": {"job": job["id"], "stage": data.get("stage"), "percent": data.get("percent"),
                                "detail": data.get("detail", "")}}
        if data["status"] != "running":
            break
        time.sleep(1.0)
    if data["status"] != "completed":
        yield {"text": f"Video failed: {data.get('error') or data['status']}"}
        return
    links = "\n".join(f"![video](/api/gallery/{i}/file/video.mp4)" for i in data.get("items", []))
    yield {"text": f"Video created and saved to the gallery.\n{links}\nScript used:\n{data.get('script', '')[:1500]}"}


def _compact(convo: list[dict[str, Any]], keep: int = 3, limit: int = 700) -> None:
    """Older tool results only need a summary - keeps long agent runs inside the context."""
    tool_indexes = [i for i, m in enumerate(convo) if m.get("role") == "tool"]
    for index in tool_indexes[:-keep]:
        content = convo[index]["content"]
        if len(content) > limit:
            convo[index]["content"] = content[:limit] + " …[trimmed]"


def run(messages: list[dict[str, Any]], options: dict[str, Any] | None = None) -> Iterator[dict[str, Any]]:
    """Yield {"step"}, {"result"}, {"progress"} events and finally {"answer", "steps"[, "form"]}."""
    options = options or {}
    convo = [{"role": "system", "content": SYSTEM.format(date=time.strftime("%Y-%m-%d"))}]
    convo += [m for m in messages if m["role"] != "system"]
    enabled = set(options.get("tools") or [t["function"]["name"] for t in TOOLS])
    tools = [t for t in TOOLS if t["function"]["name"] in enabled]
    language = str(options.get("language") or "")
    steps: list[dict[str, Any]] = []
    known: set[str] = {"wikipedia.org", "en.wikipedia.org", "tr.wikipedia.org", "github.com", "bing.com",
                       "duckduckgo.com"}
    done_calls: set[tuple[str, str]] = set()
    for m in messages:
        if m["role"] == "user":
            known |= _hosts_in(m["content"] if isinstance(m["content"], str) else json.dumps(m["content"]))
    for _ in range(MAX_STEPS):
        _compact(convo)
        reply = llm.chat_tools(convo, tools, temperature=options.get("temperature", 0.3),
                               frequency_penalty=0.4, max_tokens=3000)
        calls = reply.get("tool_calls") or []
        if not calls and not steps and "ask_user" in enabled and _asks_questions(reply.get("content") or ""):
            # Small models often ask in prose; turn the questions into a proper form.
            forced = llm.chat_tools(convo + [{"role": "assistant", "content": reply.get("content") or ""},
                                             {"role": "user", "content": "Put exactly these questions into the "
                                              "ask_user tool now, each with short options."}],
                                    [t for t in tools if t["function"]["name"] == "ask_user"], temperature=0.2,
                                    tool_choice={"type": "function", "function": {"name": "ask_user"}})
            calls = forced.get("tool_calls") or []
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
            args = args if isinstance(args, dict) else {}
            step = {"tool": name, "detail": _summary(name, args)}
            yield {"step": step}
            if name == "ask_user" and name in enabled:
                form = _form(args)
                step["ok"] = True
                steps.append(step)
                yield {"answer": form["intro"], "steps": steps, "form": form}
                return
            signature = (name, json.dumps(args, sort_keys=True))
            if name not in enabled:
                result = f"Unknown tool '{name}'."
            elif signature in done_calls and name not in {"read_page", "current_time"}:
                result = "You already did exactly this. Use the results you have, or try something different."
            elif name == "open_page" and _host(str(args.get("url", ""))) not in known:
                result = ("Refused: that address did not appear in any search result or page. Use web_search "
                          "and open one of the URLs it returns.")
            elif name == "make_video":
                result = "Video failed."
                for event in _video(args, language):
                    if "progress" in event:
                        yield event
                    else:
                        result = event["text"]
            else:
                result = execute(name, args)
                known |= _hosts_in(result)
            done_calls.add(signature)
            step["ok"] = not result.startswith(("Unknown tool", "Bad arguments", "The browser is not", "Refused",
                                                "Video failed", "Video is not"))
            steps.append(step)
            yield {"result": {"tool": name, "preview": result[:240]}}
            convo.append({"role": "tool", "tool_call_id": call.get("id", name), "content": result})
    # out of steps: ask for the best answer with what we have
    convo.append({"role": "user", "content": "Stop using tools now and give your best final answer."})
    final = llm.complete(convo, temperature=0.3, frequency_penalty=0.4, max_tokens=3000)
    yield {"answer": final, "steps": steps}


def _asks_questions(text: str) -> bool:
    """A reply that is mostly a list of questions back to the user."""
    lines = [line for line in text.splitlines() if line.strip()]
    questions = [line for line in lines if line.rstrip().endswith(("?", "?)", "؟", "？")) or "?" in line]
    return len(questions) >= 2 and len(text) < 2500


def _form(args: dict[str, Any]) -> dict[str, Any]:
    questions = []
    for index, raw in enumerate(args.get("questions") or []):
        if not isinstance(raw, dict) or not str(raw.get("question") or "").strip():
            continue
        options = [str(o)[:80] for o in (raw.get("options") or []) if str(o).strip()][:6]
        questions.append({"id": str(raw.get("id") or f"q{index + 1}")[:30], "question": str(raw["question"])[:200],
                          "options": options})
    return {"intro": str(args.get("intro") or "")[:300], "questions": questions[:4]}
