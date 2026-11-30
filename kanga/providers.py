"""Local-or-cloud switch for images, voice and speech recognition (chat lives
in :mod:`engines.llm`).

Every function takes the capability it serves (``image`` / ``video_image``,
``tts`` / ``video_voice``, ``stt``); :func:`cloud.engine` says whether that
capability runs here on the drive or at a cloud provider, and with which model.
Everything returns plain bytes, so callers never care which one answered.
"""

from __future__ import annotations

import base64
import io
import re
import time
import wave
from typing import Any

import requests

from . import cloud, settings, store

TIMEOUT = 180


class ProviderError(RuntimeError):
    """A provider is not configured or the service refused the request."""


def _check(response: requests.Response) -> requests.Response:
    if response.status_code >= 400:
        try:
            detail = response.json().get("error", {})
            detail = detail.get("message") if isinstance(detail, dict) else detail
        except ValueError:
            detail = response.text
        raise ProviderError(f"provider.http_{response.status_code}: {str(detail)[:200]}")
    return response


def _cloud(cap: str) -> tuple[str, dict[str, str], str, dict[str, Any]]:
    try:
        return cloud.target(cap)
    except cloud.CloudError as exc:
        raise ProviderError(str(exc)) from exc


def pcm16_to_wav(pcm: bytes, rate: int, channels: int = 1) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as out:
        out.setnchannels(channels)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(pcm)
    return buffer.getvalue()


def is_local(cap: str) -> bool:
    return cloud.engine(cap)["mode"] == "local"


# ---------------------------------------------------------------------------
# text to speech
# ---------------------------------------------------------------------------

def tts(text: str, voice_id: str = "", speed: float = 1.0, speaker: int = 0, language: str = "",
        cap: str = "tts", style: str = "") -> bytes:
    """Speech as WAV bytes. ``style`` is a delivery hint ("calm documentary narrator")
    for the cloud voices that take one (Gemini, OpenAI gpt-4o voices); others ignore it."""
    if not is_local(cap):
        url, headers, model, entry = _cloud(cap)
        voice = voice_id or entry["voice"]
        if entry["provider"] == "elevenlabs":
            response = requests.post(
                f"{url}/text-to-speech/{voice or '21m00Tcm4TlvDq8ikWAM'}", params={"output_format": "pcm_24000"},
                headers=headers, timeout=TIMEOUT,
                json={"text": text[:5000], "model_id": model or "eleven_multilingual_v2",
                      "voice_settings": {"speed": max(0.7, min(float(speed), 1.2))}})
            return pcm16_to_wav(_check(response).content, 24000)
        if entry["provider"] == "gemini":
            return _gemini_tts(f"{style}: {text}" if style else text, model, voice, headers)
        if entry["provider"] == "deepgram":
            voice_model = voice if voice.startswith("aura") else (model or "aura-2-thalia-en")
            response = requests.post(f"{url}/speak", headers=headers, timeout=TIMEOUT, json={"text": text[:2000]},
                                     params={"model": voice_model, "encoding": "linear16", "sample_rate": 24000,
                                             "container": "wav"})
            return _check(response).content
        voices = cloud.PROVIDERS[entry["provider"]].get("voices") or ["alloy"]
        body = {"model": model, "input": text[:4096], "voice": voice or voices[0], "response_format": "wav",
                "speed": max(0.25, min(float(speed), 4.0))}
        if style and "gpt-4o" in model:
            body["instructions"] = style
        return _check(requests.post(f"{url}/audio/speech", json=body, headers=headers, timeout=TIMEOUT)).content
    from .engines import voice  # local

    prefs = settings.load()
    available = voice.installed()["voices"]
    chosen = next((v for v in (voice_id, prefs["tts_voice"]) if v and v in available), "") \
        or voice.default_voice(language or prefs["user_language"])
    if not chosen:
        raise ProviderError("voice.missing")
    return voice.synthesize(text, chosen, speed, speaker)


GEMINI_NATIVE = "https://generativelanguage.googleapis.com/v1beta"


def _gemini_current(kind: str) -> str:
    """Google renames preview models; find the current one for ``kind`` ("tts" or "text") in the live list."""
    names = [m.removeprefix("models/") for m in cloud.list_models("gemini")]
    if kind == "tts":
        pool = [m for m in names if "tts" in m]
    else:
        pool = [m for m in names if "flash" in m and not any(x in m for x in ("tts", "image", "live", "audio", "lite"))]
    pool.sort(key=lambda m: ("preview" in m or "exp" in m, [-int(x) for x in re.findall(r"\d+", m)][:2]))
    return pool[0] if pool else ""


def _gemini(model: str, body: dict[str, Any], headers: dict[str, str], kind: str = "text") -> dict[str, Any]:
    model = model.removeprefix("models/")
    clean = {k: v for k, v in headers.items() if k != "Authorization"}
    response = requests.post(f"{GEMINI_NATIVE}/models/{model}:generateContent", json=body, timeout=TIMEOUT,
                             headers=clean)
    if response.status_code == 404:  # the model was retired or renamed: use the current one
        current = _gemini_current(kind)
        if current and current != model:
            response = requests.post(f"{GEMINI_NATIVE}/models/{current}:generateContent", json=body,
                                     timeout=TIMEOUT, headers=clean)
    return _check(response).json()


def _gemini_parts(payload: dict[str, Any]) -> list[dict[str, Any]]:
    candidates = payload.get("candidates") or []
    if not candidates:
        raise ProviderError("provider.empty_reply")
    return (candidates[0].get("content") or {}).get("parts") or []


def _gemini_tts(text: str, model: str, voice: str, headers: dict[str, str]) -> bytes:
    """Gemini speech: 24 kHz 16-bit mono PCM, wrapped as WAV."""
    body = {"contents": [{"parts": [{"text": text[:8000]}]}],
            "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {
                "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice or "Kore"}}}}}
    for part in _gemini_parts(_gemini(model or "gemini-2.5-flash-preview-tts", body, headers, "tts")):
        data = (part.get("inlineData") or part.get("inline_data") or {}).get("data")
        if data:
            return pcm16_to_wav(base64.b64decode(data), 24000)
    raise ProviderError("provider.no_audio")


def _gemini_stt(wav: bytes, model: str, language: str, headers: dict[str, str]) -> dict[str, Any]:
    ask = "Transcribe this audio exactly, word for word. Reply with the transcript only."
    if language:
        ask += f" The speech is in language code '{language}'."
    audio = {"inline_data": {"mime_type": "audio/wav", "data": base64.b64encode(wav).decode()}}
    body = {"contents": [{"parts": [audio, {"text": ask}]}], "generationConfig": {"temperature": 0}}
    text = "".join(p.get("text", "") for p in _gemini_parts(_gemini(model or "gemini-2.5-flash", body, headers)))
    return {"text": text.strip(), "language": language, "seconds": 0}


# ---------------------------------------------------------------------------
# speech to text
# ---------------------------------------------------------------------------

def stt(wav: bytes, language: str = "", model_id: str = "", cap: str = "stt") -> dict[str, Any]:
    if not is_local(cap):
        url, headers, model, entry = _cloud(cap)
        if entry["provider"] == "gemini":
            return _gemini_stt(wav, model, language, headers)
        if entry["provider"] == "deepgram":
            params = {"model": model or "nova-3", "smart_format": "true", "punctuate": "true"}
            params.update({"language": language} if language else {"detect_language": "true"})
            response = requests.post(f"{url}/listen", params=params, data=wav, timeout=TIMEOUT,
                                     headers={**headers, "Content-Type": "audio/wav"})
            channel = (_check(response).json().get("results", {}).get("channels") or [{}])[0]
            text = ((channel.get("alternatives") or [{}])[0]).get("transcript", "")
            return {"text": text, "language": channel.get("detected_language", language), "seconds": 0}
        if entry["provider"] == "elevenlabs":
            data = {"model_id": model or "scribe_v1", **({"language_code": language} if language else {})}
            response = requests.post(f"{url}/speech-to-text", files={"file": ("audio.wav", wav, "audio/wav")},
                                     data=data, headers=headers, timeout=TIMEOUT)
            payload = _check(response).json()
            return {"text": payload.get("text", ""), "language": payload.get("language_code", language), "seconds": 0}
        data = {"model": model}
        if language:
            data["language"] = language
        response = requests.post(f"{url}/audio/transcriptions", files={"file": ("audio.wav", wav, "audio/wav")},
                                 data=data, headers=headers, timeout=TIMEOUT)
        payload = _check(response).json()
        return {"text": payload.get("text", ""), "language": payload.get("language", language), "seconds": 0}
    from .engines import voice

    model = model_id or settings.load()["stt_model"] or next(iter(voice.installed()["stt"]), "")
    if not model:
        raise ProviderError("voice.stt_missing")
    return voice.transcribe(wav, model, language)


# ---------------------------------------------------------------------------
# images
# ---------------------------------------------------------------------------

def image_available(cap: str = "image") -> bool:
    if not is_local(cap):
        entry = cloud.engine(cap)
        return entry["provider"] == "custom" or bool(cloud.keys.get(cloud.key_name(entry["provider"])))
    from . import hub

    return any(p["installed"] for p in hub.image_pack_status())


def _api_size(width: int, height: int) -> str:
    if abs(width - height) < 64:
        return "1024x1024"
    return "1024x1536" if height > width else "1536x1024"


def image(prompt: str, width: int = 1024, height: int = 1024, seed: int = -1,
          timeout: float = 900, cap: str = "image") -> list[bytes]:
    """PNG/JPEG bytes for ``prompt`` (English works best for local models)."""
    if not is_local(cap):
        url, headers, model, _ = _cloud(cap)
        body = {"model": model, "prompt": prompt[:4000], "n": 1, "size": _api_size(width, height)}
        response = requests.post(f"{url}/images/generations", json=body, headers=headers, timeout=TIMEOUT)
        out = []
        for item in _check(response).json().get("data", []):
            if item.get("b64_json"):
                out.append(base64.b64decode(item["b64_json"]))
            elif item.get("url"):
                out.append(_check(requests.get(item["url"], timeout=TIMEOUT)).content)
        if not out:
            raise ProviderError("provider.no_image")
        return out

    from . import hub
    from .engines import gpu
    from .engines import image as sd

    packs = [p for p in hub.image_pack_status() if p["installed"]]
    if not packs:
        raise ProviderError("image.pack_missing")
    preferred = settings.load().get("image_pack") or ""
    pack = next((p for p in packs if p["id"] == preferred), packs[0])
    gpu.make_room_for("image")
    width, height = (max(256, int(width) // 16 * 16), max(256, int(height) // 16 * 16))
    result = sd.submit({"prompt": prompt, "width": width, "height": height, "seed": int(seed),
                        "batch_count": 1, "output_format": "png",
                        "model": {"recipe": pack["recipe"], "models": pack["models"]}})
    if not result.get("ok"):
        raise ProviderError(f"image.{result.get('reason')}: {result.get('detail', '')}"[:300])
    job_id = result["job"]["id"]
    deadline = time.time() + timeout
    while time.time() < deadline:
        data = sd.job(job_id)
        status = data.get("status")
        if status == "completed":
            images = sd.decode_images(data.get("result") or {})
            if images:
                return images
            raise ProviderError("provider.no_image")
        if status in {"failed", "cancelled", "missing"}:
            raise ProviderError(f"image.failed: {data.get('error')}"[:300])
        time.sleep(0.8)
    sd.cancel(job_id)
    raise ProviderError("image.timeout")


def save_image(png: bytes, prompt: str, by: str = "kanga", extra: dict[str, Any] | None = None) -> dict[str, Any]:
    name = "image.png" if png[:4] == b"\x89PNG" else "image.jpg"
    return store.add_item("image", {name: png}, {"title": prompt[:80], "prompt": prompt, "final_prompt": prompt,
                                                 "by": by, **(extra or {})})
