"""Conversations: context assembly, the translation bridge and persistence.

Each stored message keeps the user's-language text (``content``) and, when the
bridge was used, the model-language text (``model_content``) that is replayed
to the model on later turns - so the model always reasons in one language.
"""

from __future__ import annotations

import json
import math
import re
import threading
import time
import uuid
from collections.abc import Iterator
from typing import Any

from . import personas, settings, store, translate
from .engines import llm

MAX_ATTACH_CHARS = 400_000


def new_chat(persona: str = "assistant", title: str = "") -> dict[str, Any]:
    chat = {"id": store.new_id("c"), "title": title, "persona": persona, "created": time.time(),
            "messages": [], "pinned": False, "options": {}}
    return store.save_chat(chat)


def _attachment_block(attachments: list[dict[str, Any]]) -> str:
    blocks = []
    for item in attachments or []:
        if item.get("text"):
            text = str(item["text"])[:MAX_ATTACH_CHARS]
            blocks.append(f'<document name="{item.get("name", "file")}">\n{text}\n</document>')
    return "\n\n".join(blocks)


def _images(attachments: list[dict[str, Any]]) -> list[str]:
    return [a["image"] for a in attachments or [] if str(a.get("image", "")).startswith("data:image/")]


def _context_budget() -> int:
    state = llm.state()
    plan = state.get("plan") or {}
    return int(plan.get("ctx") or 8192)


WORD = re.compile(r"\w+", re.UNICODE)
KEEP_RECENT = 6  # messages that are never summarised


def _terms(text: str) -> list[str]:
    return [w for w in WORD.findall(text.lower()) if len(w) > 2]


def relevant_excerpts(document: str, query: str, max_chars: int) -> str:
    """Documents larger than the room left: keep the opening and the passages
    most relevant to the question (BM25 over ~1,200-character chunks), in order."""
    if len(document) <= max_chars:
        return document
    chunks, current = [], ""
    for paragraph in re.split(r"\n\s*\n", document):
        if current and len(current) + len(paragraph) > 1200:
            chunks.append(current)
            current = ""
        current = f"{current}\n\n{paragraph}".strip() if current else paragraph
        while len(current) > 2400:
            chunks.append(current[:1200])
            current = current[1200:]
    if current:
        chunks.append(current)
    words = [_terms(c) for c in chunks]
    query_terms = set(_terms(query))
    count = len(chunks)
    average = sum(len(w) for w in words) / max(count, 1)
    frequency: dict[str, int] = {}
    for chunk_words in words:
        for term in set(chunk_words):
            frequency[term] = frequency.get(term, 0) + 1
    scores = []
    for index, chunk_words in enumerate(words):
        score = 0.0
        for term in query_terms:
            tf = chunk_words.count(term)
            if tf:
                idf = math.log(1 + (count - frequency[term] + 0.5) / (frequency[term] + 0.5))
                score += idf * tf * 2.2 / (tf + 1.2 * (0.25 + 0.75 * len(chunk_words) / max(average, 1)))
        scores.append((score, index))
    chosen, used = {0}, len(chunks[0])
    for score, index in sorted(scores, reverse=True):
        if used + len(chunks[index]) > max_chars:
            continue
        if score <= 0 and len(chosen) > 3:
            break
        chosen.add(index)
        used += len(chunks[index])
    parts, last = [], -1
    for index in sorted(chosen):
        if index != last + 1:
            parts.append("[…]")
        parts.append(chunks[index])
        last = index
    return "[Long document - showing the opening and the passages most relevant to the question.]\n\n" + \
        "\n\n".join(parts)


def build_messages(chat: dict[str, Any], system_extra: str = "") -> list[dict[str, Any]]:
    persona = personas.get(chat.get("persona", "assistant"))
    system = persona["prompt"]
    custom = (chat.get("options") or {}).get("system")
    if custom:
        system = custom
    if system_extra:
        system += "\n\n" + system_extra
    system += f"\n\nCurrent date: {time.strftime('%Y-%m-%d')}."
    budget = int(_context_budget() * 0.8) * 4  # chars, leaving room for the answer
    summary = chat.get("summary") or {}
    messages_all = chat["messages"]
    latest_question = next((m.get("model_content") or m.get("content") or "" for m in reversed(messages_all)
                            if m["role"] == "user"), "")
    used = len(system)
    history: list[dict[str, Any]] = []
    dropped = 0
    for position, message in enumerate(reversed(messages_all)):
        text = message.get("model_content") or message.get("content") or ""
        if message.get("attachments_text"):
            room = max(budget - used - len(text) - 2000, 4000)
            text = relevant_excerpts(message["attachments_text"], latest_question, room) + "\n\n" + text
        if used + len(text) > budget and history:
            dropped = len(messages_all) - position
            break
        used += len(text)
        entry: dict[str, Any] = {"role": message["role"], "content": text}
        if message.get("images") and message["role"] == "user":
            entry["content"] = [{"type": "text", "text": text}] + [
                {"type": "image_url", "image_url": {"url": url}} for url in message["images"]]
        history.append(entry)
    if dropped and summary.get("text"):
        system += ("\n\nSummary of the earlier part of this conversation (older messages are not shown):\n"
                   + summary["text"])
    return [{"role": "system", "content": system}] + list(reversed(history))


def needs_summary(chat: dict[str, Any]) -> bool:
    """True when the conversation outgrows ~60 % of the context and the
    summary does not yet cover the older messages."""
    older = chat["messages"][:-KEEP_RECENT]
    if not older:
        return False
    size = sum(len(m.get("model_content") or m.get("content") or "") for m in chat["messages"])
    covered = (chat.get("summary") or {}).get("upto", 0)
    return size > _context_budget() * 4 * 0.6 and len(older) - covered >= 4


def summarise(chat_id: str) -> None:
    """Fold everything but the last messages into a running summary (background)."""
    try:
        chat = store.load_chat(chat_id)
        if not needs_summary(chat):
            return
        older = chat["messages"][:-KEEP_RECENT]
        previous = (chat.get("summary") or {}).get("text", "")
        transcript = "\n".join(f"{m['role']}: {(m.get('model_content') or m.get('content') or '')[:3000]}"
                               for m in older[(chat.get("summary") or {}).get("upto", 0):])
        prompt = ("Update the running summary of a conversation. Keep every fact, decision, name, number, "
                  "file and open question; drop small talk. Max 300 words, bullet points.\n\n"
                  f"Current summary:\n{previous or '(none)'}\n\nNew messages:\n{transcript[-24000:]}")
        text = llm.complete([{"role": "user", "content": prompt}], temperature=0.2, max_tokens=700)
        fresh = store.load_chat(chat_id)  # the user may have sent more in the meantime
        fresh["summary"] = {"text": llm._strip_think(text).strip(), "upto": len(older), "updated": time.time()}
        store.save_chat(fresh)
    except Exception:  # noqa: BLE001 - best effort; the chat works without a summary
        return


def _event(kind: str, **data: Any) -> str:
    return json.dumps({"type": kind, **data}, ensure_ascii=False) + "\n"


def send(chat_id: str, content: str, attachments: list[dict[str, Any]] | None = None,
         use_bridge: bool | None = None, options: dict[str, Any] | None = None,
         regenerate: bool = False) -> Iterator[str]:
    """Stream NDJSON events for one turn and persist the result."""
    chat = store.load_chat(chat_id)
    prefs = settings.load()
    bridge = prefs["translate_chat"] if use_bridge is None else use_bridge
    user_lang, model_lang = prefs["user_language"], prefs["model_language"]
    options = {**(chat.get("options") or {}), **(options or {})}

    try:
        if regenerate:
            while chat["messages"] and chat["messages"][-1]["role"] == "assistant":
                chat["messages"].pop()
            if not chat["messages"]:
                yield _event("error", key="chat.nothing_to_regenerate")
                return
        else:
            message: dict[str, Any] = {"id": uuid.uuid4().hex[:10], "role": "user", "content": content,
                                       "created": time.time()}
            attach_text = _attachment_block(attachments or [])
            if attach_text:
                message["attachments_text"] = attach_text
                message["attachments"] = [{"name": a.get("name"), "chars": len(a.get("text", ""))}
                                          for a in attachments or [] if a.get("text")]
            images = _images(attachments or [])
            if images:
                message["images"] = images
            # Persist the user's message first, so a failure later never loses it.
            chat["messages"].append(message)
            if not chat.get("title"):
                chat["title"] = content.strip().splitlines()[0][:60] if content.strip() else "…"
            store.save_chat(chat)
            if bridge and user_lang != model_lang:
                yield _event("status", key="chat.translating_in")
                message["model_content"] = translate.translate(content, model_lang)
                yield _event("translated_in", text=message["model_content"])

        yield _event("status", key="chat.thinking")
        started = time.time()
        parts: list[str] = []
        stats: dict[str, Any] = {}
        stream_live = not (bridge and user_lang != model_lang)
        steps: list[dict[str, Any]] = []
        if options.get("agent"):
            from . import agent

            answer, form = "", None
            for event in agent.run(build_messages(chat), {**options, "language": user_lang}):
                if "step" in event:
                    yield _event("agent_step", step=event["step"])
                elif "result" in event:
                    yield _event("agent_result", result=event["result"])
                elif "progress" in event:
                    yield _event("agent_progress", progress=event["progress"])
                elif "answer" in event:
                    answer, steps = llm._strip_think(event["answer"]), event["steps"]
                    form = event.get("form")
            if stream_live:
                for piece in re.findall(r"\S+\s*", answer):
                    yield _event("delta", text=piece)
        else:
            for chunk in llm.stream(build_messages(chat), temperature=options.get("temperature", 0.7),
                                    top_p=options.get("top_p"), max_tokens=options.get("max_tokens")):
                if "delta" in chunk:
                    parts.append(chunk["delta"])
                    yield _event("delta" if stream_live else "model_delta", text=chunk["delta"])
                elif chunk.get("done"):
                    stats = chunk
            answer = llm._strip_think("".join(parts))
        reply: dict[str, Any] = {"id": uuid.uuid4().hex[:10], "role": "assistant", "created": time.time(),
                                 "model": stats.get("model"), "tps": stats.get("tps"),
                                 "seconds": round(time.time() - started, 1)}
        if steps:
            reply["steps"] = steps
        if options.get("agent") and form:
            if not stream_live:  # the bridge is on: show the questions in the user's language too
                form = _translate_form(form, user_lang)
            reply["form"] = form
        if not stream_live:
            yield _event("status", key="chat.translating_out")
            reply["model_content"] = answer
            translated: list[str] = []
            for block in translate.translate_blocks(answer, user_lang):
                translated.append(block)
                yield _event("delta", text=("\n\n" if len(translated) > 1 else "") + block)
            reply["content"] = "\n\n".join(translated)
        else:
            reply["content"] = answer
        chat["messages"].append(reply)
        store.save_chat(chat)
        yield _event("final", message=reply, title=chat.get("title"))
        if needs_summary(chat):
            threading.Thread(target=summarise, args=(chat["id"],), name="summary", daemon=True).start()
        yield _event("done", stats={k: stats.get(k) for k in ("tps", "ttft", "usage", "model")})
    except llm.Unavailable as exc:
        _save_after_error(chat, regenerate)
        yield _event("error", key=f"error.{exc.reason}", detail=exc.detail)
    except Exception as exc:  # noqa: BLE001
        _save_after_error(chat, regenerate)
        yield _event("error", key="error.generic", detail=f"{type(exc).__name__}: {exc}"[:300])


def _save_after_error(chat: dict[str, Any], regenerate: bool) -> None:
    """A failed regenerate keeps the previous answer (nothing is saved); a failed
    new message keeps the user's message. Never raise from here (e.g. vault locked)."""
    if regenerate:
        return
    try:
        store.save_chat(chat)
    except Exception:  # noqa: BLE001
        pass


def _translate_form(form: dict[str, Any], target: str) -> dict[str, Any]:
    lines = [form.get("intro", "")]
    for question in form.get("questions", []):
        lines += [question["question"], *question["options"]]
    try:
        joined = "\n".join(line.replace("\n", " ") for line in lines)
        out = translate.translate(joined, target).split("\n")
    except llm.Unavailable:
        return form
    if len(out) != len(lines):
        return form
    cursor = iter(out)
    translated = {"intro": next(cursor), "questions": []}
    for question in form.get("questions", []):
        translated["questions"].append({"id": question["id"], "question": next(cursor),
                                        "options": [next(cursor) for _ in question["options"]]})
    return translated


WRITE_ACTIONS = {
    "improve": "Improve the text: fix grammar, spelling and flow while keeping the meaning and voice.",
    "shorten": "Make the text about half as long while keeping every key point.",
    "expand": "Expand the text with more detail, examples and depth, keeping the same voice.",
    "formal": "Rewrite the text in a formal, professional tone.",
    "casual": "Rewrite the text in a friendly, casual tone.",
    "simplify": "Rewrite the text so a 12-year-old can understand it.",
    "bullets": "Turn the text into a clear bulleted summary.",
    "continue": "Continue writing the text naturally from where it stops. Output only the continuation.",
    "title": "Suggest 5 strong titles for the text, one per line.",
    "email": "Rewrite the text as a polished email with subject line.",
    "social": "Turn the text into an engaging social media post with a hook and 3-5 hashtags.",
    "translate": "Translate the text into {language}.",
    "custom": "{instruction}",
}


def write_action(action: str, text: str, instruction: str = "", language: str = "") -> Iterator[str]:
    template = WRITE_ACTIONS.get(action, WRITE_ACTIONS["custom"])
    task = template.format(instruction=instruction or "Improve the text.",
                           language=translate.name(language or settings.load()["user_language"]))
    keep_lang = "" if action == "translate" else \
        " Answer in the same language as the text."
    messages = [
        {"role": "system", "content": "You are a world-class editor. Follow the task exactly. Output only the "
                                      "resulting text, without preface or explanation." + keep_lang},
        {"role": "user", "content": f"Task: {task}\n\n---\n{text}"},
    ]
    try:
        for chunk in llm.stream(messages, temperature=0.6):
            if "delta" in chunk:
                yield _event("delta", text=chunk["delta"])
            elif chunk.get("done"):
                yield _event("done", stats={k: chunk.get(k) for k in ("tps", "model")})
    except llm.Unavailable as exc:
        yield _event("error", key=f"error.{exc.reason}", detail=exc.detail)
