"""Kanga HTTP API + static UI. Loopback only, DNS-rebinding and cross-origin safe."""

from __future__ import annotations

import asyncio
import io
import json
import os
import re
import threading
import time
import zipfile
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import Body, FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import (
    APP_NAME,
    __version__,
    browser,
    chat,
    cloud,
    documents,
    downloads,
    gguf,
    hardware,
    hub,
    keys,
    optimizer,
    paths,
    personas,
    providers,
    settings,
    store,
    translate,
    usb,
    vault,
    video,
)
from .engines import gpu, image, llm, voice

LOOPBACK = {"127.0.0.1", "localhost", "[::1]", "::1"}


class ApiError(Exception):
    def __init__(self, key: str, status: int = 400, **extra: Any):
        super().__init__(key)
        self.key, self.status, self.extra = key, status, extra


@asynccontextmanager
async def lifespan(_: FastAPI):
    paths.ensure()
    downloads.load()
    hardware.refresh_async()
    downloads.resume_interrupted()
    keys.migrate_from_settings()
    yield
    browser.close()
    llm.stop()
    image.stop()
    vault.lock()


app = FastAPI(title=APP_NAME, version=__version__, lifespan=lifespan, docs_url="/api/docs",
              openapi_url="/api/openapi.json", redoc_url=None)


@app.middleware("http")
async def guard(request: Request, call_next):
    host = (request.headers.get("host") or "").rsplit(":", 1)[0].lower()
    if host not in LOOPBACK:
        return JSONResponse({"error": "forbidden_host"}, status_code=403)
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        origin = request.headers.get("origin")
        if origin and origin.split("://", 1)[-1].rsplit(":", 1)[0].lower() not in LOOPBACK:
            return JSONResponse({"error": "forbidden_origin"}, status_code=403)
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    if request.url.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response


@app.exception_handler(ApiError)
async def _api_error(_: Request, exc: ApiError):
    return JSONResponse({"error": exc.key, **exc.extra}, status_code=exc.status)


@app.exception_handler(vault.Locked)
async def _locked(_: Request, __: vault.Locked):
    return JSONResponse({"error": "vault.locked"}, status_code=423)


@app.exception_handler(video.VideoError)
async def _video_error(_: Request, exc: video.VideoError):
    key, _, detail = str(exc).partition(":")
    return JSONResponse({"error": key, "detail": detail.strip()}, status_code=409)


@app.exception_handler(providers.ProviderError)
async def _provider_error(_: Request, exc: providers.ProviderError):
    key, _, detail = str(exc).partition(":")
    return JSONResponse({"error": key, "detail": detail.strip()}, status_code=409)


@app.exception_handler(llm.Unavailable)
async def _llm_unavailable(_: Request, exc: llm.Unavailable):
    return JSONResponse({"error": exc.reason, "detail": exc.detail}, status_code=409)


def _alive(generator):
    """A long answer or agent run counts as activity: the vault must not auto-lock in the middle of it."""
    for chunk in generator:
        vault.touch()
        yield chunk


def _ndjson(generator) -> StreamingResponse:
    return StreamingResponse(_alive(generator), media_type="application/x-ndjson",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


# ---------------------------------------------------------------------------
# system
# ---------------------------------------------------------------------------

@app.get("/api/health")
def health() -> dict:
    return {"ok": True, "app": APP_NAME, "version": __version__}


@app.get("/api/status")
def status() -> dict:
    prefs = settings.public()
    return {"version": __version__, "prefs": prefs, "vault": vault.status(), "llm": llm.state(),
            "image": {"installed": image.binary() is not None, "running": image.running()},
            "voice": voice.installed(), "models": len(llm.local_models()), "root": str(paths.ROOT)}


@app.get("/api/system")
def system() -> dict:
    hw = hardware.snapshot()
    return {"hardware": hw.to_dict(), "probed": hardware.is_ready(), "budget": optimizer.budget(hw),
            "host": hardware.fingerprint(hw), "drive": usb.here(), "storage": store.storage_usage()}


@app.get("/api/system/live")
def system_live() -> dict:
    return hardware.live()


@app.get("/api/settings")
def get_settings() -> dict:
    return settings.public()


@app.post("/api/settings")
def set_settings(payload: dict = Body(...)) -> dict:
    secret = {k: payload.pop(k) for k in list(payload) if keys.valid(keys.LEGACY.get(k, k))}
    if secret:
        try:
            keys.set_many(secret)
        except vault.Locked as exc:
            raise ApiError("vault.locked", 423) from exc
    before = settings.load()
    saved = settings.save(payload)
    if before.get("engines", {}).get("chat") != saved.get("engines", {}).get("chat") and not llm.is_local("chat"):
        llm.stop()  # the chat moved to the cloud: free the GPU
    return settings.public()


@app.get("/api/cloud")
def cloud_catalog() -> dict:
    """Cloud providers per capability (no secrets: only whether a key is stored)."""
    return {"providers": cloud.catalog(), "engines": cloud.clean_engines(settings.load().get("engines"))}


@app.get("/api/cloud/models")
def cloud_models(provider: str = Query(...), url: str = Query("")) -> dict:
    if provider not in cloud.PROVIDERS:
        raise ApiError("provider.unknown", 404)
    if url and not url.startswith(("http://", "https://")):
        raise ApiError("provider.bad_url")
    return {"models": cloud.list_models(provider, url)}


@app.get("/api/keys")
def get_keys() -> dict:
    """Which API keys are set (masked) - the keys themselves never leave the server."""
    return keys.masked()


# ---------------------------------------------------------------------------
# vault
# ---------------------------------------------------------------------------

@app.get("/api/vault")
def vault_status() -> dict:
    return vault.status()


@app.post("/api/vault/setup")
def vault_setup(payload: dict = Body(...)) -> dict:
    try:
        vault.setup(str(payload.get("password", "")))
    except ValueError as exc:
        raise ApiError(str(exc)) from exc
    count = store.encrypt_everything()
    return {**vault.status(), "encrypted": count}


@app.post("/api/vault/unlock")
def vault_unlock(payload: dict = Body(...)) -> dict:
    try:
        vault.unlock(str(payload.get("password", "")))
    except vault.BadPassword as exc:
        time.sleep(0.8)  # slow down guessing
        raise ApiError("vault.bad_password", 401) from exc
    except ValueError as exc:
        raise ApiError(str(exc)) from exc
    return vault.status()


@app.post("/api/vault/lock")
def vault_lock() -> dict:
    vault.lock()
    return vault.status()


@app.post("/api/vault/password")
def vault_password(payload: dict = Body(...)) -> dict:
    try:
        vault.change_password(str(payload.get("old", "")), str(payload.get("new", "")))
    except vault.BadPassword as exc:
        raise ApiError("vault.bad_password", 401) from exc
    except ValueError as exc:
        raise ApiError(str(exc)) from exc
    return vault.status()


@app.post("/api/vault/disable")
def vault_disable(payload: dict = Body(...)) -> dict:
    try:
        vault.unlock(str(payload.get("password", "")))
    except vault.BadPassword as exc:
        raise ApiError("vault.bad_password", 401) from exc
    count = store.decrypt_everything()
    paths.VAULT_FILE.unlink(missing_ok=True)
    vault.lock()
    return {**vault.status(), "decrypted": count}


# ---------------------------------------------------------------------------
# chat
# ---------------------------------------------------------------------------

@app.get("/api/chats")
def chats() -> dict:
    return {"items": store.list_chats()}


@app.post("/api/chats")
def chat_create(payload: dict = Body(default={})) -> dict:
    return chat.new_chat(str(payload.get("persona") or "assistant"))


@app.get("/api/chats/{chat_id}")
def chat_get(chat_id: str) -> dict:
    try:
        return store.load_chat(chat_id)
    except (FileNotFoundError, ValueError) as exc:
        raise ApiError("chat.not_found", 404) from exc


@app.patch("/api/chats/{chat_id}")
def chat_update(chat_id: str, payload: dict = Body(...)) -> dict:
    data = chat_get(chat_id)
    for key in ("title", "persona", "pinned", "options"):
        if key in payload:
            data[key] = payload[key]
    if isinstance(payload.get("append"), dict):
        # e.g. an image generated from the chat composer (/img ...)
        import uuid as _uuid

        item = payload["append"]
        data["messages"].append({"id": _uuid.uuid4().hex[:10], "role": "user" if item.get("role") == "user" else "assistant",
                                 "content": str(item.get("content", ""))[:20000], "created": time.time()})
    if "messages" in payload and isinstance(payload["messages"], list):
        ids = {m.get("id") for m in payload["messages"]}
        data["messages"] = [m for m in data["messages"] if m.get("id") in ids]
    return store.save_chat(data)


@app.delete("/api/chats/{chat_id}")
def chat_delete(chat_id: str) -> dict:
    store.delete_chat(chat_id)
    return {"ok": True}


@app.post("/api/chats/{chat_id}/send")
def chat_send(chat_id: str, payload: dict = Body(...)) -> StreamingResponse:
    chat_get(chat_id)
    return _ndjson(chat.send(chat_id, str(payload.get("content") or ""), payload.get("attachments") or [],
                             payload.get("translate"), payload.get("options") or {},
                             bool(payload.get("regenerate"))))


@app.get("/api/chats/{chat_id}/export")
def chat_export(chat_id: str, fmt: str = Query("md")) -> Response:
    data = chat_get(chat_id)
    if fmt == "json":
        body = json.dumps(data, ensure_ascii=False, indent=2).encode()
        return Response(body, media_type="application/json",
                        headers={"Content-Disposition": f'attachment; filename="{chat_id}.json"'})
    lines = [f"# {data.get('title') or 'Kanga chat'}", ""]
    for m in data["messages"]:
        lines += [f"**{'You' if m['role'] == 'user' else 'Kanga'}**", "", m.get("content", ""), ""]
    return Response("\n".join(lines).encode(), media_type="text/markdown",
                    headers={"Content-Disposition": f'attachment; filename="{chat_id}.md"'})


@app.get("/api/personas")
def personas_list() -> dict:
    return {"items": personas.all_personas()}


@app.post("/api/personas")
def personas_save(payload: dict = Body(...)) -> dict:
    return {"items": personas.save_custom(payload.get("items") or [])}


@app.post("/api/write")
def write(payload: dict = Body(...)) -> StreamingResponse:
    return _ndjson(chat.write_action(str(payload.get("action") or "improve"), str(payload.get("text") or ""),
                                     str(payload.get("instruction") or ""), str(payload.get("language") or "")))


@app.post("/api/translate")
def translate_text(payload: dict = Body(...)) -> dict:
    text = str(payload.get("text") or "")
    target = str(payload.get("target") or settings.load()["user_language"])
    return {"text": translate.translate(text, target), "target": target}


@app.post("/api/documents/extract")
async def document_extract(request: Request, name: str = Query(...)) -> dict:
    data = await request.body()
    if len(data) > 200 * 1024 * 1024:
        raise ApiError("documents.too_large")
    try:
        text = await asyncio.to_thread(documents.extract, name, data)
    except ValueError as exc:
        raise ApiError(str(exc)) from exc
    return {"name": name, "text": text, "chars": len(text), "tokens": llm.tokenize_count(text[:200_000])
            if len(text) < 200_000 else len(text) // 4}


# ---------------------------------------------------------------------------
# LLM runtime + model hub
# ---------------------------------------------------------------------------

@app.get("/api/llm")
def llm_state() -> dict:
    chat_engine = cloud.engine("chat")
    data = {**llm.state(), "backend": chat_engine["mode"], "engine": chat_engine, "model_id": llm.default_model()}
    return data


@app.get("/api/llm/models")
def llm_models() -> dict:
    return {"items": llm.local_models(), "active": llm.default_model()}


@app.get("/api/llm/plan")
def llm_plan(model: str = Query(""), profile: str = Query(""), ctx: int = Query(-1)) -> dict:
    info = llm.plan_for(model or llm.default_model(), profile or None, None if ctx < 0 else ctx)
    if not info:
        raise ApiError("llm.no_model", 404)
    return info


@app.post("/api/llm/start")
def llm_start(payload: dict = Body(default={})) -> dict:
    model_id = str(payload.get("model") or "")
    if model_id:
        settings.save({"llm_model": model_id, "engines": {"chat": {"mode": "local"}}})
        if llm.state()["model"] and llm.state()["model"] != model_id:
            llm.stop()
    result = llm.start(model_id)
    if not result.get("ok"):
        raise ApiError(f"llm.{result.get('reason')}", 409, detail=result.get("detail", ""), log=result.get("log", []))
    return result


@app.post("/api/llm/stop")
def llm_stop() -> dict:
    return llm.stop()


@app.post("/api/llm/install")
def llm_install_runtime() -> dict:
    return llm.install()


@app.get("/api/llm/logs")
def llm_logs() -> dict:
    return {"lines": llm.log.tail(200)}


@app.get("/api/llm/devices")
def llm_devices() -> dict:
    return {"items": llm.devices(), "chosen": llm.pick_device(llm.devices())}


@app.delete("/api/llm/models")
def llm_delete(id: str = Query(...)) -> dict:
    path = llm.model_path(id)
    if path is None:
        raise ApiError("llm.not_found", 404)
    if llm.state()["model"] == id:
        llm.stop()
    for part in gguf.split_parts(path):  # a split model: every part, not just the first
        part.unlink(missing_ok=True)
    projector = llm.find_projector(path) if path.parent.exists() else None
    remaining = [p for p in path.parent.glob("*.gguf") if p != projector]
    if projector and not remaining:
        projector.unlink()
    if path.parent != paths.LLM_DIR and not any(path.parent.iterdir()):
        path.parent.rmdir()
    return {"ok": True}


@app.get("/api/hub/recommend")
def hub_recommend(profile: str = Query("smart")) -> dict:
    return {"items": hub.recommend(profile), "budget": optimizer.budget()}


@app.get("/api/hub/search")
def hub_search(q: str = Query(""), kind: str = Query("llm"), sort: str = Query("downloads")) -> dict:
    try:
        return {"items": hub.search(q, kind, 40, sort)}
    except Exception as exc:
        raise ApiError("network.failed", 502, detail=str(exc)[:200]) from exc


@app.get("/api/hub/repo")
def hub_repo(repo: str = Query(..., pattern=r"^[\w.\-]+/[\w.\-]+$"), profile: str = Query("smart")) -> dict:
    try:
        entry = next((e for e in hub.LLM_CATALOG if e["repo"] == repo), None)
        return hub.rank_repo(repo, profile, entry)
    except Exception as exc:
        raise ApiError("network.failed", 502, detail=str(exc)[:200]) from exc


@app.post("/api/hub/install")
def hub_install(payload: dict = Body(...)) -> dict:
    repo = str(payload.get("repo") or "")
    if payload.get("id"):
        entry = next((e for e in hub.LLM_CATALOG if e["id"] == payload["id"]), None)
        if entry is None:
            raise ApiError("hub.unknown", 404)
        repo = entry["repo"]
    llm.install()
    try:
        return hub.install_llm(repo, str(payload.get("file") or ""), str(payload.get("profile") or "smart"),
                               bool(payload.get("vision", True)))
    except FileNotFoundError as exc:
        raise ApiError("hub.no_file", 404, detail=str(exc)) from exc
    except Exception as exc:
        raise ApiError("network.failed", 502, detail=str(exc)[:200]) from exc


@app.get("/api/hub/image-packs")
def hub_image_packs() -> dict:
    return {"items": hub.image_pack_status()}


@app.post("/api/hub/image-install")
def hub_image_install(payload: dict = Body(...)) -> dict:
    image.install()
    try:
        return hub.install_image_pack(str(payload.get("id")))
    except KeyError as exc:
        raise ApiError("hub.unknown", 404) from exc
    except Exception as exc:
        raise ApiError("network.failed", 502, detail=str(exc)[:200]) from exc


@app.get("/api/downloads")
def downloads_list() -> dict:
    return {"items": downloads.list_jobs()}


@app.post("/api/downloads/{job_id}/{action}")
def downloads_action(job_id: str, action: str) -> dict:
    handler = {"pause": downloads.pause, "resume": downloads.resume, "cancel": downloads.cancel,
               "remove": downloads.remove}.get(action)
    if handler is None:
        raise ApiError("downloads.unknown_action", 404)
    handler(job_id)
    return {"ok": True}


# ---------------------------------------------------------------------------
# image
# ---------------------------------------------------------------------------

_image_jobs: dict[str, dict[str, Any]] = {}


@app.get("/api/image/catalog")
def image_catalog() -> dict:
    data = image.catalog()
    data["packs"] = hub.image_pack_status()
    return data


@app.post("/api/image/generate")
def image_generate(payload: dict = Body(...)) -> dict:
    prompt = str(payload.get("prompt") or "").strip()
    if not prompt:
        raise ApiError("image.prompt_required")
    final = prompt
    if payload.get("translate", True) or payload.get("enhance"):
        try:
            final = translate.image_prompt(prompt, bool(payload.get("enhance")))
        except llm.Unavailable:
            final = prompt  # no text model: send the prompt as written
    negative = str(payload.get("negative") or "")
    if negative and payload.get("translate", True):
        try:
            negative = translate.translate(negative, "en")
        except llm.Unavailable:
            pass
    request: dict[str, Any] = {
        "prompt": final, "negative_prompt": negative,
        "width": int(payload.get("width") or 1024), "height": int(payload.get("height") or 1024),
        "seed": int(payload.get("seed") if payload.get("seed") is not None else -1),
        "batch_count": max(1, min(int(payload.get("count") or 1), 8)),
        "preview": "proj", "preview_interval": 1, "output_format": "png",
    }
    sample: dict[str, Any] = {}
    if payload.get("steps"):
        sample["sample_steps"] = int(payload["steps"])
    if payload.get("cfg") is not None:
        sample["guidance"] = {"txt_cfg": float(payload["cfg"])}
    if sample:
        request["sample_params"] = sample
    if payload.get("init_image"):
        request["init_image"] = str(payload["init_image"]).split(",", 1)[-1]
        request["strength"] = float(payload.get("strength") or 0.6)
    if not providers.is_local("image"):
        return _cloud_image(prompt, final, negative, request)
    pack_id = payload.get("pack")
    if pack_id:
        pack = next((p for p in hub.image_pack_status() if p["id"] == pack_id), None)
        if pack is None or not pack["installed"]:
            raise ApiError("image.pack_missing", 409)
        request["model"] = {"recipe": pack["recipe"], "models": pack["models"]}
    elif payload.get("recipe"):
        request["model"] = {"recipe": payload["recipe"], "models": payload.get("models") or {}}
    gpu.make_room_for("image")  # translation is done; free VRAM held by the chat model
    result = image.submit(request)
    if not result.get("ok"):
        raise ApiError(f"image.{result.get('reason')}", 409, detail=result.get("detail", ""))
    job_id = result["job"]["id"]
    _image_jobs[job_id] = {"prompt": prompt, "final_prompt": final, "negative": negative,
                           "params": {k: request[k] for k in ("width", "height", "seed", "batch_count")},
                           "pack": pack_id, "saved": []}
    return {"job_id": job_id, "final_prompt": final}


_cloud_jobs: dict[str, dict[str, Any]] = {}


def _cloud_image(prompt: str, final: str, negative: str, request: dict[str, Any]) -> dict:
    """Images from the cloud provider chosen in Settings, shaped like an sd-server job."""
    job_id = "api-" + store.new_id()[-6:]
    job: dict[str, Any] = {"id": job_id, "status": "generating", "progress": None, "queue_position": 0,
                           "error": None, "items": []}
    _cloud_jobs[job_id] = job

    def run() -> None:
        try:
            for index in range(request["batch_count"]):
                for png in providers.image(final, request["width"], request["height"], request["seed"]):
                    record = providers.save_image(png, prompt, extra={
                        "final_prompt": final, "negative": negative, "index": index,
                        "params": {k: request[k] for k in ("width", "height", "seed")},
                        "pack": "api:" + cloud.engine("image")["provider"]})
                    job["items"].append(record["id"])
            job["status"] = "completed"
        except Exception as exc:  # noqa: BLE001
            job.update(status="failed", error={"message": str(exc)[:300]})

    threading.Thread(target=run, name="cloud-image", daemon=True).start()
    return {"job_id": job_id, "final_prompt": final}


@app.get("/api/image/jobs/{job_id}")
def image_job(job_id: str) -> dict:
    if job_id in _cloud_jobs:
        return dict(_cloud_jobs[job_id])
    data = image.job(job_id)
    info = _image_jobs.get(job_id, {})
    out = {k: data.get(k) for k in ("id", "status", "progress", "queue_position", "error")}
    preview = data.get("preview") or {}
    if preview.get("b64_json") or preview.get("image"):
        out["preview"] = "data:image/png;base64," + (preview.get("b64_json") or preview.get("image"))
    if data.get("status") == "completed" and info is not None and not info.get("saved"):
        for index, png in enumerate(image.decode_images(data.get("result") or {})):
            record = store.add_item("image", {"image.png": png}, {
                "title": info.get("prompt", "")[:80], "prompt": info.get("prompt"),
                "final_prompt": info.get("final_prompt"), "negative": info.get("negative"),
                "params": info.get("params"), "pack": info.get("pack"), "index": index})
            info.setdefault("saved", []).append(record["id"])
    out["items"] = info.get("saved", []) if info else []
    return out


@app.post("/api/image/jobs/{job_id}/cancel")
def image_cancel(job_id: str) -> dict:
    return image.cancel(job_id)


@app.post("/api/image/install")
def image_install() -> dict:
    return image.install()


@app.get("/api/image/logs")
def image_logs() -> dict:
    return {"lines": image.log.tail(200)}


# ---------------------------------------------------------------------------
# voice
# ---------------------------------------------------------------------------

@app.get("/api/voice/catalog")
def voice_catalog() -> dict:
    return voice.catalog()


@app.post("/api/voice/install")
def voice_install(payload: dict = Body(...)) -> dict:
    result = voice.install(str(payload.get("id")))
    if not result.get("ok"):
        raise ApiError(result.get("error", "voice.failed"))
    return result


@app.post("/api/voice/tts")
def voice_tts(payload: dict = Body(...)) -> Response:
    text = str(payload.get("text") or "").strip()
    if not text:
        raise ApiError("voice.missing")
    language = str(payload.get("translate_to") or settings.load()["user_language"] or "")
    if payload.get("translate_to"):
        text = translate.translate(text, str(payload["translate_to"]))
    voice_id = str(payload.get("voice") or "")
    try:
        cap = payload.get("cap") if payload.get("cap") in {"tts", "video_voice"} else "tts"
        wav = providers.tts(text[:20000], voice_id, float(payload.get("speed") or 1.0),
                            int(payload.get("speaker") or 0), language, cap=cap)
    except FileNotFoundError as exc:
        raise ApiError("voice.not_installed", 404) from exc
    except providers.ProviderError as exc:
        raise ApiError(str(exc).split(":")[0], 409, detail=str(exc)[:300]) from exc
    except RuntimeError as exc:
        raise ApiError(str(exc) if str(exc).startswith("voice.") else "voice.failed", 500) from exc
    if payload.get("save"):
        store.add_item("audio", {"speech.wav": wav}, {"title": text[:80], "text": text,
                                                      "voice": voice_id or cloud.engine("tts")["provider"]})
    return Response(wav, media_type="audio/wav")


@app.post("/api/voice/stt")
async def voice_stt(request: Request, model: str = Query(""), lang: str = Query(""),
                    translate_to: str = Query(""), save: bool = Query(False)) -> dict:
    data = await request.body()
    if len(data) > 200 * 1024 * 1024:
        raise ApiError("voice.too_long", 413)
    try:
        result = await asyncio.to_thread(providers.stt, data, lang, model)
    except (ValueError, EOFError) as exc:
        raise ApiError("voice.bad_audio") from exc
    except FileNotFoundError as exc:
        raise ApiError("voice.not_installed", 404) from exc
    except providers.ProviderError as exc:
        reason = str(exc).split(":")[0]
        raise ApiError("voice.no_stt" if reason == "voice.stt_missing" else reason, 409, detail=str(exc)[:300]) from exc
    result.setdefault("seconds", 0)
    if translate_to and result["text"]:
        result["translated"] = await asyncio.to_thread(translate.translate, result["text"], translate_to)
    if save and result["text"]:
        store.add_item("transcript", {"audio.wav": data, "transcript.txt": result["text"].encode()},
                       {"title": result["text"][:80], "text": result["text"], "seconds": result["seconds"]})
    return result


# ---------------------------------------------------------------------------
# gallery
# ---------------------------------------------------------------------------

@app.get("/api/gallery")
def gallery(kind: str = Query(""), q: str = Query(""), favorites: bool = Query(False)) -> dict:
    return {"items": store.list_items(kind, q, favorites), "vault": vault.status()}


@app.post("/api/gallery")
def gallery_add(payload: dict = Body(...)) -> dict:
    """Save a text document (from the editor or a chat answer)."""
    text = str(payload.get("text") or "")
    if not text:
        raise ApiError("gallery.empty")
    name = "document.md"
    return store.add_item("document", {name: text.encode("utf-8")},
                          {"title": str(payload.get("title") or text[:60]), "chars": len(text)})


@app.get("/api/gallery/{item_id}")
def gallery_item(item_id: str) -> dict:
    try:
        return store.get_item(item_id)
    except (FileNotFoundError, ValueError) as exc:
        raise ApiError("gallery.not_found", 404) from exc


@app.get("/api/gallery/{item_id}/file/{name}")
def gallery_file(item_id: str, name: str, request: Request, download: bool = Query(False)) -> Response:
    try:
        data = store.item_file(item_id, name)
    except (FileNotFoundError, ValueError) as exc:
        raise ApiError("gallery.not_found", 404) from exc
    media = {".png": "image/png", ".jpg": "image/jpeg", ".wav": "audio/wav", ".txt": "text/plain; charset=utf-8",
             ".md": "text/markdown; charset=utf-8", ".mp4": "video/mp4",
             ".json": "application/json", ".mp3": "audio/mpeg", ".webp": "image/webp"}.get(Path(name).suffix.lower(),
                                                                              "application/octet-stream")
    headers = {"Content-Disposition": f'attachment; filename="{item_id}-{name}"'} if download else {}
    headers["Accept-Ranges"] = "bytes"
    match = re.match(r"bytes=(\d*)-(\d*)$", request.headers.get("range", ""))
    if match and data:
        start = int(match.group(1)) if match.group(1) else max(len(data) - int(match.group(2) or 0), 0)
        end = int(match.group(2)) if match.group(1) and match.group(2) else len(data) - 1
        end = min(end, len(data) - 1)
        if start > end:
            return Response(status_code=416, headers={"Content-Range": f"bytes */{len(data)}"})
        headers["Content-Range"] = f"bytes {start}-{end}/{len(data)}"
        return Response(data[start:end + 1], status_code=206, media_type=media, headers=headers)
    return Response(data, media_type=media, headers=headers)


@app.patch("/api/gallery/{item_id}")
def gallery_update(item_id: str, payload: dict = Body(...)) -> dict:
    return store.update_item(item_id, payload)


@app.delete("/api/gallery/{item_id}")
def gallery_delete(item_id: str) -> dict:
    store.delete_item(item_id)
    return {"ok": True}


@app.post("/api/gallery/export")
def gallery_export(payload: dict = Body(...)) -> Response:
    """Zip selected items (decrypted) for sharing."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as bundle:
        for item_id in payload.get("ids") or []:
            try:
                meta = store.get_item(item_id)
            except (FileNotFoundError, ValueError):
                continue  # deleted meanwhile
            for name in meta.get("files", []):
                bundle.writestr(f"{item_id}/{name}", store.item_file(item_id, name))
            bundle.writestr(f"{item_id}/meta.json", json.dumps(meta, ensure_ascii=False, indent=1))
    return Response(buffer.getvalue(), media_type="application/zip",
                    headers={"Content-Disposition": 'attachment; filename="kanga-export.zip"'})


# ---------------------------------------------------------------------------
# drive tools
# ---------------------------------------------------------------------------

@app.get("/api/usb/drives")
def usb_drives() -> dict:
    return {"here": usb.here(), "drives": usb.drives(), "clone": usb.clone_status()}


@app.post("/api/usb/speed")
def usb_speed() -> dict:
    return usb.speed_test()


@app.post("/api/usb/clone")
def usb_clone(payload: dict = Body(...)) -> dict:
    result = usb.clone(str(payload.get("target")), list(payload.get("models") or []), bool(payload.get("data")))
    if not result.get("ok"):
        raise ApiError(result.get("error", "usb.failed"), 409, **{k: v for k, v in result.items() if k != "error"})
    return result


@app.get("/api/browser")
def browser_status() -> dict:
    return {"available": browser.available(), "open": browser.is_open(), "tabs": browser.tabs()}


@app.post("/api/browser/open")
def browser_open(payload: dict = Body(default={})) -> dict:
    if not browser.available():
        raise ApiError("browser.missing", 409)
    result = browser.open_window()
    if payload.get("url"):
        browser.goto(str(payload["url"]))
    return result


@app.get("/api/browser/screenshot")
def browser_screenshot() -> Response:
    if not browser.is_open():
        raise ApiError("browser.closed", 409)
    return Response(browser.screenshot(), media_type="image/jpeg")


@app.post("/api/browser/close")
def browser_close() -> dict:
    browser.close()
    return {"ok": True}


@app.post("/api/open")
def open_folder(payload: dict = Body(...)) -> dict:
    target = {"root": paths.ROOT, "models": paths.MODELS_DIR, "gallery": paths.GALLERY_DIR,
              "llm": paths.LLM_DIR, "image": paths.IMAGE_DIR}.get(str(payload.get("target")))
    if target is None or not target.exists():
        raise ApiError("open.not_found", 404)
    if os.name == "nt":
        os.startfile(str(target))
    else:
        import subprocess
        import sys

        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(target)],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return {"ok": True}


@app.post("/api/shutdown")
def shutdown() -> dict:
    """Stop engines and exit (so the drive can be ejected safely)."""
    def bye() -> None:
        time.sleep(0.5)
        browser.close()
        llm.stop()
        image.stop()
        vault.lock()
        os._exit(0)

    threading.Thread(target=bye, daemon=True).start()
    return {"ok": True}


# ---------------------------------------------------------------------------
# video studio
# ---------------------------------------------------------------------------

@app.get("/api/drafts/{page}")
def get_draft(page: str) -> dict:
    """What was typed and chosen on a page last time (restored when the page opens)."""
    if vault.enabled() and not vault.unlocked():
        raise ApiError("vault.locked", 423)
    return {"draft": store.get_draft(page)}


@app.put("/api/drafts/{page}")
def put_draft(page: str, payload: dict = Body(...)) -> dict:
    try:
        ok = store.save_draft(page, payload.get("draft"))
    except vault.Locked as exc:
        raise ApiError("vault.locked", 423) from exc
    if not ok:
        raise ApiError("drafts.invalid", 400)
    return {"ok": True}


@app.get("/api/video/options")
def video_options() -> dict:
    return video.options_info()


@app.post("/api/video/script")
def video_script(payload: dict = Body(...)) -> dict:
    subject = str(payload.get("subject") or "").strip()[:500]
    if not subject:
        raise ApiError("video.no_subject")
    if payload.get("style") == "documentary":
        from . import documentary

        parts = documentary.write_documentary(subject, str(payload.get("language") or ""),
                                              max(1, min(int(payload.get("minutes") or 5), 20)))
        return {"script": documentary.as_script(parts)}
    script = video.generate_script(subject, str(payload.get("language") or ""),
                                   max(1, min(int(payload.get("paragraphs") or 1), 10)))
    return {"script": script}


@app.post("/api/video/terms")
def video_terms(payload: dict = Body(...)) -> dict:
    subject = str(payload.get("subject") or "").strip()[:500]
    script = str(payload.get("script") or "").strip()[:20000]
    if not subject and not script:
        raise ApiError("video.no_subject")
    return {"terms": video.generate_terms(subject or script[:120], script or subject)}


@app.post("/api/video/split")
def video_split(payload: dict = Body(...)) -> dict:
    """Script -> scenes, so the editor can show them before rendering."""
    from . import documentary

    return {"scenes": documentary.scenes_from_script(str(payload.get("script") or "")[:60000])}


@app.post("/api/video/generate")
def video_generate(payload: dict = Body(...)) -> dict:
    return video.start(payload)


@app.get("/api/video/jobs/{job_id}")
def video_job(job_id: str) -> dict:
    return video.job(job_id)


@app.post("/api/video/jobs/{job_id}/cancel")
def video_cancel(job_id: str) -> dict:
    video.cancel(job_id)
    return {"ok": True}


@app.get("/api/video/project/{item_id}")
def video_project(item_id: str) -> dict:
    try:
        project = json.loads(store.item_file(item_id, "project.json"))
    except (FileNotFoundError, ValueError) as exc:
        raise ApiError("gallery.not_found", 404) from exc
    return project


# ---------------------------------------------------------------------------
# live events
# ---------------------------------------------------------------------------

@app.get("/api/events")
async def events(request: Request) -> StreamingResponse:
    async def stream():
        last = ""
        while not await request.is_disconnected():
            jobs = [j for j in downloads.list_jobs() if j["status"] in {"queued", "running", "verifying", "paused", "error"}
                    or time.time() - j.get("finished", 0) < 8]
            payload = {"downloads": jobs, "llm": llm.state(), "vault": vault.status(),
                       "clone": usb.clone_status(), "video": video.current()}
            data = json.dumps(payload, default=str)
            if data != last:
                last = data
                yield f"data: {data}\n\n"
            else:
                yield ": ping\n\n"
            await asyncio.sleep(1.0)

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.api_route("/api/{rest:path}", methods=["GET", "POST", "DELETE", "PUT", "PATCH"])
def api_404(rest: str) -> None:
    raise HTTPException(404, "not found")


if (paths.WEB_DIR / "index.html").is_file():
    app.mount("/", StaticFiles(directory=str(paths.WEB_DIR), html=True), name="web")
else:
    @app.get("/")
    def no_ui() -> Response:
        return Response("<h1>Kanga API is running</h1><p>Build the UI: <code>cd web && npm run build</code></p>",
                        media_type="text/html")


