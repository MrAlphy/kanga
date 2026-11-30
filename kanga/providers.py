"""Local-or-cloud switch for every engine except chat (which lives in
:mod:`engines.llm`).

Each capability has a ``*_engine`` setting. ``local`` (the default) runs on this
computer from the drive; the cloud options take an API key from :mod:`keys`.
Everything returns plain bytes so callers never care which one answered.
"""

from __future__ import annotations

import base64
import io
import time
import wave
from typing import Any

import requests

from . import keys, settings, store

TIMEOUT = 180


class ProviderError(RuntimeError):
    """A provider is not configured or the service refused the request."""


def _bearer(name: str) -> dict[str, str]:
    key = keys.get(name)
    if not key:
        raise ProviderError(f"provider.{name}_missing")
    return {"Authorization": f"Bearer {key}"}


def _check(response: requests.Response) -> requests.Response:
    if response.status_code >= 400:
        try:
            detail = response.json().get("error", {})
            detail = detail.get("message") if isinstance(detail, dict) else detail
        except ValueError:
            detail = response.text
        raise ProviderError(f"provider.http_{response.status_code}: {str(detail)[:200]}")
    return response


def pcm16_to_wav(pcm: bytes, rate: int, channels: int = 1) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as out:
        out.setnchannels(channels)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(pcm)
    return buffer.getvalue()


# ---------------------------------------------------------------------------
# text to speech
# ---------------------------------------------------------------------------

def tts_engine() -> str:
    return settings.load()["tts_engine"]


def tts(text: str, voice_id: str = "", speed: float = 1.0, speaker: int = 0, language: str = "") -> bytes:
    """Speech as WAV bytes."""
    prefs = settings.load()
    engine = prefs["tts_engine"]
    if engine == "openai":
        body = {"model": prefs["tts_api_model"] or "gpt-4o-mini-tts", "input": text[:4096],
                "voice": voice_id or prefs["tts_api_voice"] or "alloy", "response_format": "wav",
                "speed": max(0.25, min(float(speed), 4.0))}
        response = requests.post(prefs["tts_api_url"].rstrip("/") + "/audio/speech", json=body,
                                 headers=_bearer("tts_api_key"), timeout=TIMEOUT)
        return _check(response).content
    if engine == "elevenlabs":
        key = keys.get("tts_api_key")
        if not key:
            raise ProviderError("provider.tts_api_key_missing")
        voice = voice_id or prefs["tts_api_voice"] or "21m00Tcm4TlvDq8ikWAM"
        response = requests.post(
            f"https://api.elevenlabs.io/v1/text-to-speech/{voice}", params={"output_format": "pcm_24000"},
            headers={"xi-api-key": key}, timeout=TIMEOUT,
            json={"text": text[:5000], "model_id": prefs["tts_api_model"] or "eleven_multilingual_v2",
                  "voice_settings": {"speed": max(0.7, min(float(speed), 1.2))}})
        return pcm16_to_wav(_check(response).content, 24000)
    from .engines import voice  # local

    available = voice.installed()["voices"]
    chosen = next((v for v in (voice_id, prefs["tts_voice"]) if v and v in available), "") \
        or voice.default_voice(language or prefs["user_language"])
    if not chosen:
        raise ProviderError("voice.missing")
    return voice.synthesize(text, chosen, speed, speaker)


# ---------------------------------------------------------------------------
# speech to text
# ---------------------------------------------------------------------------

def stt(wav: bytes, language: str = "", model_id: str = "") -> dict[str, Any]:
    prefs = settings.load()
    if prefs["stt_engine"] == "api":
        files = {"file": ("audio.wav", wav, "audio/wav")}
        data = {"model": prefs["stt_api_model"] or "whisper-1"}
        if language:
            data["language"] = language
        response = requests.post(prefs["stt_api_url"].rstrip("/") + "/audio/transcriptions", files=files,
                                 data=data, headers=_bearer("stt_api_key"), timeout=TIMEOUT)
        payload = _check(response).json()
        return {"text": payload.get("text", ""), "language": payload.get("language", language)}
    from .engines import voice

    model = model_id or prefs["stt_model"] or next(iter(voice.installed()["stt"]), "")
    if not model:
        raise ProviderError("voice.stt_missing")
    return voice.transcribe(wav, model, language)


# ---------------------------------------------------------------------------
# images
# ---------------------------------------------------------------------------

def image_available() -> bool:
    if settings.load()["image_engine"] == "api":
        return bool(keys.get("image_api_key"))
    from . import hub

    return any(p["installed"] for p in hub.image_pack_status())


def _api_size(width: int, height: int) -> str:
    if abs(width - height) < 64:
        return "1024x1024"
    return "1024x1536" if height > width else "1536x1024"


def image(prompt: str, width: int = 1024, height: int = 1024, seed: int = -1,
          timeout: float = 900) -> list[bytes]:
    """PNG/JPEG bytes for ``prompt`` (English works best for local models)."""
    prefs = settings.load()
    if prefs["image_engine"] == "api":
        body = {"model": prefs["image_api_model"] or "gpt-image-1", "prompt": prompt[:4000], "n": 1,
                "size": _api_size(width, height)}
        response = requests.post(prefs["image_api_url"].rstrip("/") + "/images/generations", json=body,
                                 headers=_bearer("image_api_key"), timeout=TIMEOUT)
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
    preferred = prefs.get("image_pack") or ""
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
