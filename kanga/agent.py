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

from . import browser, settings, store, webread
from .engines import llm

MAX_STEPS = 10
RESULT_LIMIT = 7000

SYSTEM = (
    "You are Kanga Agent, an assistant on the user's own computer that gets things done with tools.\n"
    "HOW TO PICK A TOOL:\n"
    "- Facts, news, prices, people, how-tos, anything you are not sure of -> research (one call usually "
    "answers it; call it again only with a different, more specific question).\n"
    "- The user gives a web address, or you need one page from the research sources -> read_url.\n"
    "- Only for clicking, typing into a site or pages that need JavaScript -> browser.\n"
    "- Weather -> weather. Maths -> calculator. Date/time -> current_time.\n"
    "- Pictures -> generate_image: write the detailed English prompt yourself from whatever the user said, in any "
    "language - never ask the user for an English or more detailed description. If there is no subject at all, "
    "pick an appealing one. Videos -> make_video (style documentary for a YouTube documentary). Read something aloud -> speak.\n"
    "- The user's files -> search_gallery. This computer / AI models -> system_info. Keep text -> save_note.\n"
    "- Greetings, opinions, writing, translation, explanations you already know -> answer directly, no tool.\n"
    "- Important details missing (e.g. a video without a topic) -> ask_user with short multiple-choice "
    "questions. Never ask questions in plain text. If the user said to decide, choose sensible defaults.\n"
    "RULES: one tool call at a time; read each result before the next step; never repeat an identical call; "
    "never invent URLs, numbers or dates - only state what the tools returned and cite the source URLs. "
    "Never say you will do something later - either call a tool now or give the final answer. "
    "When you have the answer, reply in Markdown, briefly, with no notes about your process. Keep links to created images, videos and audio exactly as the tools return them.\n"
    "SAFETY: never enter passwords, payment or personal data; never buy, sign up, post or send anything - "
    "tell the user to do those steps in the browser themselves. Current date: {date}."
)


def _tool(name: str, description: str, properties: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {"type": "function", "function": {"name": name, "description": description,
                                             "parameters": {"type": "object", "properties": properties,
                                                            "required": required}}}


TOOLS = [
    _tool("research", "Search the web and read the best pages. Returns the relevant passages with their source "
                      "URLs. Use for any question about facts, news, prices, people, products or how-tos.",
          {"question": {"type": "string", "description": "the question, as specific as possible"},
           "english": {"type": "string", "description": "the same question in English (improves results)"}},
          ["question"]),
    _tool("read_url", "Read one web page (text and links) from its URL.",
          {"url": {"type": "string", "description": "full https:// address"}}, ["url"]),
    _tool("browser", "Drive the shared browser window for sites that need clicking or typing. "
                     "action: open (url), read, click (target = visible text of a link/button), "
                     "type (target = field label, text, submit), back.",
          {"action": {"type": "string", "enum": ["open", "read", "click", "type", "back"]},
           "url": {"type": "string"}, "target": {"type": "string"}, "text": {"type": "string"},
           "submit": {"type": "boolean"}}, ["action"]),
    _tool("weather", "Current weather and a 3-day forecast for a city.",
          {"city": {"type": "string", "description": "city name, e.g. Istanbul"}}, ["city"]),
    _tool("calculator", "Exact arithmetic, e.g. (1250*0.18)+99.", {"expression": {"type": "string"}}, ["expression"]),
    _tool("current_time", "The current local date and time.", {}, []),
    _tool("generate_image", "Create an image and save it to the gallery.",
          {"prompt": {"type": "string", "description": "detailed English description of the picture"}}, ["prompt"]),
    _tool("make_video", "Make a narrated video with subtitles and save it to the gallery (takes minutes): a short "
                        "for Reels/TikTok/Shorts, or a YouTube documentary with chapters and a YouTube pack.",
          {"subject": {"type": "string", "description": "what the video is about"},
           "style": {"type": "string", "enum": ["short", "documentary"],
                     "description": "documentary = 16:9 YouTube documentary of several minutes"},
           "minutes": {"type": "integer", "description": "documentary length in minutes (3-20)"},
           "script": {"type": "string", "description": "exact narration, only if the user gave one"},
           "aspect": {"type": "string", "enum": ["9:16", "16:9", "1:1"],
                      "description": "9:16 Reels/TikTok/Shorts, 16:9 YouTube"},
           "length": {"type": "string", "enum": ["short", "medium", "long"], "description": "~20 s, ~45 s, ~90 s"},
           "source": {"type": "string", "enum": ["auto", "ai", "wikimedia", "pexels", "pixabay", "gallery"]},
           "language": {"type": "string", "description": "narration language code, e.g. en, tr"}},
          ["subject"]),
    _tool("speak", "Read a text aloud and save the audio to the gallery.", {"text": {"type": "string"}}, ["text"]),
    _tool("save_note", "Save a Markdown note to the gallery.",
          {"title": {"type": "string"}, "text": {"type": "string"}}, ["title", "text"]),
    _tool("search_gallery", "Find the user's images, videos, audio, documents and transcripts.",
          {"query": {"type": "string"},
           "kind": {"type": "string", "enum": ["", "image", "video", "audio", "document", "transcript"]}},
          ["query"]),
    _tool("system_info", "This computer's hardware, the AI model in use and the installed models.", {}, []),
    _tool("ask_user", "Ask the user up to 4 short multiple-choice questions when important details are "
                      "missing. Ends your turn.",
          {"intro": {"type": "string", "description": "one short sentence above the questions"},
           "questions": {"type": "array", "maxItems": 4, "items": {
               "type": "object", "properties": {
                   "question": {"type": "string"},
                   "options": {"type": "array", "items": {"type": "string"}, "maxItems": 6}},
               "required": ["question", "options"]}}},
          ["questions"]),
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


_STOP = {"what", "when", "where", "which", "who", "how", "the", "and", "for", "with", "from", "that", "this", "are",
         "was", "nedir", "nerede", "nasıl", "neden", "hangi", "kimdir", "ne", "kaç", "ile", "için", "bir", "ve", "mi",
         "mı", "mu", "mü", "de", "da", "ist", "der", "die", "das", "und", "wie", "wer", "les", "des", "est",
         "que", "qui", "los", "las", "del", "por", "para", "hangisi", "midir", "olan", "olarak", "dır", "dir",
         "is", "in", "of", "on", "a", "an", "to", "does", "did", "do"}


def _stems(text: str) -> set[str]:
    """Rough multilingual stems: lower-case (Turkish-aware), first 5 letters of each content word."""
    text = text.replace("İ", "i").replace("I", "ı").lower()
    return {w[:5] for w in re.findall(r"\w+", text) if len(w) > 2 and w not in _STOP}


def _wikipedia(query: str, lang: str) -> list[tuple[str, str, str]]:
    lang = (lang or "en").split("-")[0].lower()
    lang = {"nb": "no", "zh": "zh"}.get(lang, lang)
    response = requests.get(f"https://{lang}.wikipedia.org/w/api.php", timeout=15,
                            headers={"User-Agent": "Kanga/1.0 (portable AI studio; https://github.com/mrtoksik78/kanga)"},
                            params={"action": "query", "list": "search", "srsearch": query, "format": "json",
                                    "srlimit": 4, "utf8": 1})
    hits = response.json().get("query", {}).get("search", []) if response.ok else []
    return [(f"https://{lang}.wikipedia.org/wiki/" + urllib.parse.quote(h["title"].replace(" ", "_")),
             h["title"] + " - Wikipedia", _strip(h.get("snippet", ""))) for h in hits]


def _brave(query: str) -> list[tuple[str, str, str]]:
    from . import keys

    key = keys.get("brave_key")
    if not key:
        return []
    response = requests.get("https://api.search.brave.com/res/v1/web/search", params={"q": query, "count": 10},
                            headers={"X-Subscription-Token": key, "Accept": "application/json"}, timeout=20)
    if not response.ok:
        return []
    return [(r.get("url", ""), r.get("title", ""), _strip(r.get("description", "")))
            for r in response.json().get("web", {}).get("results", [])]


SEARCH_LANGUAGE = {"value": "en"}  # set per agent run: Wikipedia is searched in the user's language too


def web_search(query: str, english: str = "") -> str:
    """Brave (with a key) or DuckDuckGo / Bing, merged with Wikipedia and ranked by relevance."""
    hits: list[tuple[str, str, str]] = []
    for engine in (_brave, _ddg_html, _ddg_lite, _bing):
        try:
            found = engine(query)
        except requests.RequestException:
            continue
        if found:
            hits += [(_unwrap(href), _strip(title), _strip(snippet)) for href, title, snippet in found[:10]] \
                if engine is not _brave else found[:10]
            break
    for lang, text in dict.fromkeys([(SEARCH_LANGUAGE["value"], query), ("en", english or query)]):
        try:
            hits += _wikipedia(" ".join(w for w in re.findall(r"\w+", text) if w.lower() not in _STOP) or text, lang)
        except (requests.RequestException, ValueError):
            continue
    queries = [q for q in (_stems(query), _stems(english)) if q]
    seen: set[str] = set()
    scored = []
    for position, (url, title, snippet) in enumerate(hits):
        if not url.startswith("http") or url in seen:
            continue
        seen.add(url)
        words = _stems(f"{title} {snippet} {urllib.parse.unquote(url)}")
        share, overlap = max(((len(q & words) / len(q), len(q & words)) for q in queries), default=(0.0, 0))
        title_hit = max((len(q & _stems(title)) / len(q) for q in queries), default=0.0)
        score = share + 0.5 * title_hit + (0.15 if "wikipedia.org" in url else 0) - position * 0.01
        scored.append((score, overlap, url, title, snippet))
    scored.sort(key=lambda r: r[0], reverse=True)
    best = scored[0][1] if scored else 0
    keep = [r for r in scored if r[1] >= max(1, best // 2)][:8]
    if not keep:
        return "No results."
    return "\n".join(f"- {title}\n  {url}\n  {snippet}" for _, _, url, title, snippet in keep)


WEATHER_CODES = {0: "clear", 1: "mainly clear", 2: "partly cloudy", 3: "overcast", 45: "fog", 48: "fog",
                 51: "light drizzle", 53: "drizzle", 55: "dense drizzle", 61: "light rain", 63: "rain",
                 65: "heavy rain", 66: "freezing rain", 67: "freezing rain", 71: "light snow", 73: "snow",
                 75: "heavy snow", 77: "snow grains", 80: "rain showers", 81: "rain showers",
                 82: "violent rain showers", 85: "snow showers", 86: "snow showers", 95: "thunderstorm",
                 96: "thunderstorm with hail", 99: "thunderstorm with hail"}


def weather(city: str) -> str:
    """Open-Meteo (free, no key); wttr.in when Open-Meteo does not answer."""
    try:
        return _open_meteo(city)
    except (requests.RequestException, ValueError, KeyError):
        pass
    try:
        return _wttr(city)
    except (requests.RequestException, ValueError, KeyError, IndexError):
        return ("The weather services could not be reached (no internet connection?). "
                "Tell the user plainly; do not guess the weather.")


def _wttr(city: str) -> str:
    data = requests.get(f"https://wttr.in/{requests.utils.quote(city)}", params={"format": "j1"}, timeout=8,
                        headers={"User-Agent": "curl/8"}).json()
    now = data["current_condition"][0]
    area = (data.get("nearest_area") or [{}])[0]
    place = ", ".join(x[0]["value"] for x in (area.get("areaName"), area.get("country")) if x)
    lines = [f"{place or city} - now: {now['weatherDesc'][0]['value']}, {now['temp_C']} °C (feels {now['FeelsLikeC']} °C), "
             f"humidity {now['humidity']} %, wind {now['windspeedKmph']} km/h, precipitation {now['precipMM']} mm"]
    for day in data.get("weather", [])[:3]:
        rain = max((int(h.get("chanceofrain", 0)) for h in day.get("hourly", [])), default=0)
        lines.append(f"{day['date']}: {day['mintempC']}-{day['maxtempC']} °C, rain chance {rain} %")
    lines.append("Source: wttr.in")
    return "\n".join(lines)


def _open_meteo(city: str) -> str:
    geo = requests.get("https://geocoding-api.open-meteo.com/v1/search",
                       params={"name": city, "count": 1, "format": "json"}, timeout=8).json()
    if not geo.get("results"):
        return f"No place called '{city}' was found."
    place = geo["results"][0]
    data = requests.get("https://api.open-meteo.com/v1/forecast", timeout=8, params={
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

    if not providers.image_available():
        return ("No image model is installed yet, so no picture was made. Tell the user plainly: open the "
                "Image page and install an image model with one click (or pick a cloud image API in Settings), "
                "then ask again. Do not ask them for a different description.")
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


def read_url(url: str) -> str:
    """Plain HTTPS first (fast, no window); the browser only for pages that need JavaScript."""
    try:
        page = webread.fetch(url)
        if len(page["text"]) >= 400 or not browser.available():
            return _page({**page, "text": page["text"][:9000]})
    except Exception as exc:  # noqa: BLE001
        if not browser.available():
            return f"Could not read {url}: {exc}"
    return _page(browser.goto(url))


def use_browser(action: str = "read", url: str = "", target: str = "", text: str = "", submit: bool = False) -> str:
    if not browser.available():
        return "The browser is not installed on this drive - use research or read_url instead."
    if action == "open":
        if not url:
            return "Missing url: call browser with action 'open' and a url."
        return _page(browser.goto(url))
    if action == "click":
        return _page(browser.click(target or text))
    if action == "type":
        if not (target and text):
            return "Missing target or text: give the field label as target and what to type as text."
        return _page(browser.type_text(target, text, bool(submit)))
    if action == "back":
        return _page(browser.back())
    return _page(browser.read())


HANDLERS: dict[str, Callable[..., str]] = {
    "research": lambda question, english="": webread.research(
        question, lambda q: web_search(q, english if english and english.strip().lower() != q.strip().lower() else "")),
    "read_url": lambda url: read_url(url),
    "browser": lambda action="read", url="", target="", text="", submit=False: use_browser(action, url, target, text, submit),
    "generate_image": lambda prompt: generate_image(prompt),
    "save_note": lambda title, text: save_note(title, text),
    "weather": lambda city: weather(city),
    "calculator": lambda expression: calculator(expression),
    "current_time": lambda: time.strftime("%A %Y-%m-%d %H:%M"),
    "speak": lambda text: speak(text),
    "search_gallery": lambda query, kind="": search_gallery(query, kind),
    "system_info": lambda: system_info(),
}
REQUIRED = {t["function"]["name"]: t["function"]["parameters"].get("required", []) for t in TOOLS}
ALIASES = {  # what small models often call things
    "web_search": "research", "search": "research", "google": "research", "search_web": "research",
    "open_page": "read_url", "open_url": "read_url", "fetch": "read_url", "read_page": "read_url",
    "browse": "browser", "click": "browser", "type_text": "browser", "image": "generate_image",
    "create_image": "generate_image", "video": "make_video", "create_video": "make_video", "tts": "speak",
    "time": "current_time", "calc": "calculator", "math": "calculator", "ask": "ask_user",
}


def repair_call(name: str, raw: Any) -> tuple[str, dict[str, Any], str]:
    """Fix the usual small-model mistakes: aliases, JSON in strings, a bare value
    instead of an object, ``{"arguments": {...}}`` wrappers. Returns (name, args, problem)."""
    name = ALIASES.get(name, name)
    args: Any = raw
    if isinstance(args, str):
        text = args.strip()
        try:
            args = json.loads(text) if text else {}
        except ValueError:
            match = re.search(r"\{.*\}", text, re.S)
            try:
                args = json.loads(match.group(0)) if match else text
            except ValueError:
                args = text
    if isinstance(args, dict) and set(args) == {"arguments"} and isinstance(args["arguments"], (dict, str)):
        return repair_call(name, args["arguments"])
    required = REQUIRED.get(name, [])
    if not isinstance(args, dict):
        args = {required[0]: str(args)} if required else {}
    if name == "research" and "question" not in args:
        for alt in ("query", "q", "search", "text", "topic"):
            if args.get(alt):
                args = {"question": str(args[alt])}
                break
    if name == "read_url" and "url" not in args and args.get("link"):
        args = {"url": args["link"]}
    missing = [r for r in required if r not in args or args[r] in (None, "", [])]
    problem = (f"Missing {', '.join(missing)}. Call {name} again with "
               + json.dumps({r: "..." for r in required}) + ".") if missing else ""
    return name, args, problem


def execute(name: str, arguments: dict[str, Any]) -> str:
    handler = HANDLERS.get(name)
    if handler is None:
        return f"Unknown tool '{name}'. Available: {', '.join(t['function']['name'] for t in TOOLS)}."
    arguments = {k: v for k, v in arguments.items()
                 if k in TOOLS[[t["function"]["name"] for t in TOOLS].index(name)]["function"]["parameters"]["properties"]}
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
    if name == "research":
        return str(args.get("question", ""))[:100]
    if name == "read_url":
        return str(args.get("url", ""))
    if name == "browser":
        return f"{args.get('url') or args.get('target') or ''}{': ' + str(args.get('text')) if args.get('text') else ''}"[:100]
    if name == "generate_image":
        return str(args.get("prompt", ""))[:80]
    if name == "calculator":
        return str(args.get("expression", ""))
    if name == "weather":
        return str(args.get("city", ""))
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
    if str(args.get("style")) == "documentary":
        options.update(style="documentary", aspect=args.get("aspect") or "16:9", transition="fade", clip_max=7,
                       music_volume=0.12, size=46, concat="sequential",
                       minutes=max(3, min(int((re.findall(r"\d+", str(args.get("minutes") or "")) or [5])[0]), 20)))
        saved = {k: v for k, v in saved.items() if k not in {"aspect", "transition", "clip_max", "size", "concat"}}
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
    system = SYSTEM.format(date=time.strftime("%Y-%m-%d"))
    if options.get("language"):
        from . import translate

        system += (f"\nALWAYS write your final answer in {translate.name(str(options['language']))}, "
                   "even when the sources are in another language.")
    convo = [{"role": "system", "content": system}]
    convo += [m for m in messages if m["role"] != "system"]
    enabled = set(options.get("tools") or [t["function"]["name"] for t in TOOLS])
    tools = [t for t in TOOLS if t["function"]["name"] in enabled]
    language = str(options.get("language") or "")
    SEARCH_LANGUAGE["value"] = language or "en"
    steps: list[dict[str, Any]] = []
    known: set[str] = {"wikipedia.org", "en.wikipedia.org", "tr.wikipedia.org", "github.com", "bing.com",
                       "duckduckgo.com"}
    done_calls: set[tuple[str, str]] = set()
    asked: list[set[str]] = []  # stems of earlier research questions (near-duplicate guard)
    for m in messages:
        if m["role"] == "user":
            known |= _hosts_in(m["content"] if isinstance(m["content"], str) else json.dumps(m["content"]))
    for _ in range(MAX_STEPS):
        _compact(convo)
        reply = llm.chat_tools(convo, tools, temperature=options.get("temperature", 0.3),
                               frequency_penalty=0.4, max_tokens=3000)
        calls = reply.get("tool_calls") or []
        last_user = next((m["content"] for m in reversed(messages) if m["role"] == "user" and isinstance(m["content"], str)), "")
        if not calls and not steps and "ask_user" in enabled and (
                _asks_questions(reply.get("content") or "") or _wants_details(last_user, reply.get("content") or "")):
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
            name, args, problem = repair_call(call.get("function", {}).get("name", ""),
                                              call.get("function", {}).get("arguments") or "{}")
            step = {"tool": name, "detail": _summary(name, args)}
            if name == "browser":
                step["action"] = str(args.get("action") or "read")
            yield {"step": step}
            if name == "ask_user" and name in enabled:
                form = _form(args)
                step["ok"] = True
                steps.append(step)
                if not form["questions"]:  # a malformed form: keep the model's own words instead of a blank answer
                    yield {"answer": form["intro"] or reply.get("content") or "", "steps": steps}
                    return
                yield {"answer": form["intro"], "steps": steps, "form": form}
                return
            signature = (name, json.dumps(args, sort_keys=True))
            if name not in enabled:
                result = f"Unknown tool '{name}'."
            elif name == "research" and _repeated(str(args.get("question", "")), asked):
                result = ("You already researched almost the same question. Read one of the URLs from the earlier "
                          "results with read_url, or answer with what you have - do not search the same thing again.")
            elif signature in done_calls and name != "current_time" and not (name == "browser" and args.get("action") == "read"):
                result = "You already did exactly this. Use the results you have, or try something different."
            elif problem:
                result = problem
            elif (name == "read_url" or (name == "browser" and args.get("action") == "open")) \
                    and _host(str(args.get("url", ""))) not in known:
                result = ("Refused: that address did not appear in any result or page. Use research first, "
                          "then read one of the URLs it returns.")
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
                if name == "research":
                    asked.append(_stems(str(args.get("question", ""))))
            done_calls.add(signature)
            step["ok"] = not result.startswith(("Unknown tool", "Bad arguments", "The browser is not", "Refused",
                                                "Video failed", "Video is not", "Missing", "Could not read"))
            steps.append(step)
            yield {"result": {"tool": name, "preview": result[:240]}}
            convo.append({"role": "tool", "tool_call_id": call.get("id", name), "content": result})
    # out of steps: ask for the best answer with what we have
    convo.append({"role": "user", "content": "Stop using tools now and give your best final answer."})
    final = llm.complete(convo, temperature=0.3, frequency_penalty=0.4, max_tokens=3000)
    yield {"answer": final, "steps": steps}


CREATE_WORDS = re.compile(r"video|reel|short|tiktok|görsel|resim|fotoğraf|çiz|image|picture|photo|draw|bild|imagen|"
                          r"vidéo|vídeo|видео|изображ|画像|動画|图片|视频", re.I)


def _repeated(question: str, asked: list[set[str]]) -> bool:
    stems = _stems(question)
    return bool(stems) and any(len(stems & earlier) >= 0.7 * len(stems) for earlier in asked)


def _wants_details(user_text: str, reply: str) -> bool:
    """The user asked to create something and the model answered with a question instead of acting."""
    return bool(CREATE_WORDS.search(user_text)) and ("?" in reply or "؟" in reply or "？" in reply
                                                    or re.search(r"belirt|söyle|sağla|verin|açıkla|please (tell|specify|let me know|provide|describe|give)|"
                                                              r"could you (provide|describe|tell)|provide (a|me|more)",
                                                              reply, re.I))


def _asks_questions(text: str) -> bool:
    """A reply that is mostly a list of questions back to the user."""
    lines = [line for line in text.splitlines() if line.strip()]
    questions = [line for line in lines if line.rstrip().endswith(("?", "?)", "؟", "？")) or "?" in line]
    return len(questions) >= 2 and len(text) < 2500


def _form(args: dict[str, Any]) -> dict[str, Any]:
    questions = []
    raw_questions = args.get("questions") or []
    if isinstance(raw_questions, str):
        raw_questions = [q for q in re.split(r"\n+|(?<=\?)\s+", raw_questions) if q.strip()]
    for index, raw in enumerate(raw_questions):
        if isinstance(raw, str):  # small models often send just the question text
            raw = {"question": raw.strip(), "options": []}
        if not isinstance(raw, dict) or not str(raw.get("question") or "").strip():
            continue
        options = [str(o)[:80] for o in (raw.get("options") or []) if str(o).strip()][:6]
        questions.append({"id": str(raw.get("id") or f"q{index + 1}")[:30], "question": str(raw["question"])[:200],
                          "options": options})
    return {"intro": str(args.get("intro") or "")[:300], "questions": questions[:4]}
