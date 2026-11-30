"""Cloud AI providers, as an optional alternative to every local engine.

Almost every provider today speaks the OpenAI API, so one client covers them
all: chat (``/chat/completions``), images (``/images/generations``), speech
(``/audio/speech``) and transcription (``/audio/transcriptions``). Each
capability in Kanga (chat, image, voice, speech recognition, and the video
studio's script / voice / footage) can independently be ``local`` or use any
provider below, with its own model. Keys are stored per provider in
:mod:`keys` - one key serves every capability of that provider.
"""

from __future__ import annotations

import time
from typing import Any

import requests

from . import keys, settings

CAPS = ("chat", "image", "tts", "stt")
VIDEO_CAPS = {"video_script": "chat", "video_voice": "tts", "video_image": "image"}

# id -> name, OpenAI-compatible base URL, capabilities, where to get a key, model suggestions
PROVIDERS: dict[str, dict[str, Any]] = {
    "openai": {"name": "OpenAI", "url": "https://api.openai.com/v1", "caps": {"chat", "image", "tts", "stt"},
               "key_url": "https://platform.openai.com/api-keys",
               "suggest": {"chat": ["gpt-5", "gpt-5-mini", "gpt-4.1", "gpt-4o-mini"], "image": ["gpt-image-1"],
                           "tts": ["gpt-4o-mini-tts", "tts-1-hd"], "stt": ["gpt-4o-transcribe", "whisper-1"]},
               "voices": ["alloy", "ash", "ballad", "coral", "echo", "fable", "nova", "onyx", "sage", "shimmer"]},
    "anthropic": {"name": "Anthropic (Claude)", "url": "https://api.anthropic.com/v1", "caps": {"chat"},
                  "key_url": "https://console.anthropic.com/settings/keys",
                  "suggest": {"chat": ["claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"]}},
    "gemini": {"name": "Google Gemini", "url": "https://generativelanguage.googleapis.com/v1beta/openai",
               "caps": {"chat", "image", "tts", "stt"}, "key_url": "https://aistudio.google.com/apikey",
               "suggest": {"chat": ["gemini-2.5-pro", "gemini-2.5-flash"], "image": ["imagen-4.0-generate-001"],
                           "tts": ["gemini-2.5-flash-preview-tts", "gemini-2.5-pro-preview-tts"],
                           "stt": ["gemini-2.5-flash", "gemini-2.5-pro", "gemini-2.5-flash-lite"]},
               "voices": ['Kore', 'Puck', 'Charon', 'Zephyr', 'Fenrir', 'Leda', 'Orus', 'Aoede', 'Callirrhoe', 'Autonoe', 'Enceladus', 'Iapetus', 'Umbriel', 'Algieba', 'Despina', 'Erinome', 'Algenib', 'Rasalgethi', 'Laomedeia', 'Achernar', 'Alnilam', 'Schedar', 'Gacrux', 'Pulcherrima', 'Achird', 'Zubenelgenubi', 'Vindemiatrix', 'Sadachbia', 'Sadaltager', 'Sulafat']},
    "openrouter": {"name": "OpenRouter (300+ models)", "url": "https://openrouter.ai/api/v1", "caps": {"chat"},
                   "key_url": "https://openrouter.ai/keys",
                   "suggest": {"chat": ["openrouter/auto", "anthropic/claude-sonnet-5-5", "google/gemini-2.5-pro",
                                        "deepseek/deepseek-chat", "meta-llama/llama-3.3-70b-instruct"]}},
    "groq": {"name": "Groq", "url": "https://api.groq.com/openai/v1", "caps": {"chat", "stt", "tts"},
             "key_url": "https://console.groq.com/keys",
             "suggest": {"chat": ["llama-3.3-70b-versatile", "openai/gpt-oss-120b", "qwen/qwen3-32b"],
                         "stt": ["whisper-large-v3-turbo"], "tts": ["playai-tts"]}},
    "mistral": {"name": "Mistral AI", "url": "https://api.mistral.ai/v1", "caps": {"chat", "stt"},
                "key_url": "https://console.mistral.ai/api-keys",
                "suggest": {"chat": ["mistral-large-latest", "mistral-medium-latest", "mistral-small-latest"],
                            "stt": ["voxtral-mini-latest"]}},
    "deepseek": {"name": "DeepSeek", "url": "https://api.deepseek.com/v1", "caps": {"chat"},
                 "key_url": "https://platform.deepseek.com/api_keys",
                 "suggest": {"chat": ["deepseek-chat", "deepseek-reasoner"]}},
    "xai": {"name": "xAI (Grok)", "url": "https://api.x.ai/v1", "caps": {"chat", "image"},
            "key_url": "https://console.x.ai", "suggest": {"chat": ["grok-4", "grok-3-mini"], "image": ["grok-2-image"]}},
    "huggingface": {"name": "Hugging Face Inference", "url": "https://router.huggingface.co/v1", "caps": {"chat"},
                    "key_url": "https://huggingface.co/settings/tokens",
                    "suggest": {"chat": ["openai/gpt-oss-120b", "Qwen/Qwen3-235B-A22B-Instruct-2507",
                                         "meta-llama/Llama-3.3-70B-Instruct"]}},
    "together": {"name": "Together AI", "url": "https://api.together.xyz/v1", "caps": {"chat", "image"},
                 "key_url": "https://api.together.ai/settings/api-keys",
                 "suggest": {"chat": ["meta-llama/Llama-3.3-70B-Instruct-Turbo", "deepseek-ai/DeepSeek-V3"],
                             "image": ["black-forest-labs/FLUX.1-schnell"]}},
    "fireworks": {"name": "Fireworks AI", "url": "https://api.fireworks.ai/inference/v1", "caps": {"chat"},
                  "key_url": "https://fireworks.ai/account/api-keys",
                  "suggest": {"chat": ["accounts/fireworks/models/llama-v3p3-70b-instruct"]}},
    "perplexity": {"name": "Perplexity", "url": "https://api.perplexity.ai", "caps": {"chat"},
                   "key_url": "https://www.perplexity.ai/settings/api", "suggest": {"chat": ["sonar-pro", "sonar"]}},
    "cerebras": {"name": "Cerebras", "url": "https://api.cerebras.ai/v1", "caps": {"chat"},
                 "key_url": "https://cloud.cerebras.ai", "suggest": {"chat": ["llama-3.3-70b", "qwen-3-32b"]}},
    "sambanova": {"name": "SambaNova", "url": "https://api.sambanova.ai/v1", "caps": {"chat"},
                  "key_url": "https://cloud.sambanova.ai/apis", "suggest": {"chat": ["Meta-Llama-3.3-70B-Instruct"]}},
    "deepinfra": {"name": "DeepInfra", "url": "https://api.deepinfra.com/v1/openai", "caps": {"chat", "image"},
                  "key_url": "https://deepinfra.com/dash/api_keys",
                  "suggest": {"chat": ["meta-llama/Llama-3.3-70B-Instruct"], "image": ["black-forest-labs/FLUX-1-schnell"]}},
    "nvidia": {"name": "NVIDIA NIM", "url": "https://integrate.api.nvidia.com/v1", "caps": {"chat"},
               "key_url": "https://build.nvidia.com", "suggest": {"chat": ["meta/llama-3.3-70b-instruct"]}},
    "qwen": {"name": "Alibaba Qwen (DashScope)", "url": "https://dashscope-intl.aliyuncs.com/compatible-mode/v1",
             "caps": {"chat"}, "key_url": "https://modelstudio.console.alibabacloud.com",
             "suggest": {"chat": ["qwen-max", "qwen-plus", "qwen-turbo"]}},
    "moonshot": {"name": "Moonshot (Kimi)", "url": "https://api.moonshot.ai/v1", "caps": {"chat"},
                 "key_url": "https://platform.moonshot.ai", "suggest": {"chat": ["kimi-k2-0905-preview"]}},
    "zai": {"name": "Z.ai (GLM)", "url": "https://api.z.ai/api/paas/v4", "caps": {"chat"},
            "key_url": "https://z.ai/manage-apikey/apikey-list", "suggest": {"chat": ["glm-4.6", "glm-4.5-air"]}},
    "cohere": {"name": "Cohere", "url": "https://api.cohere.ai/compatibility/v1", "caps": {"chat"},
               "key_url": "https://dashboard.cohere.com/api-keys", "suggest": {"chat": ["command-a-03-2025"]}},
    "siliconflow": {"name": "SiliconFlow", "url": "https://api.siliconflow.com/v1", "caps": {"chat", "image", "tts", "stt"},
                    "key_url": "https://cloud.siliconflow.com/account/ak",
                    "suggest": {"chat": ["deepseek-ai/DeepSeek-V3", "Qwen/Qwen3-235B-A22B-Instruct-2507"],
                                "image": ["black-forest-labs/FLUX.1-schnell"], "tts": ["FunAudioLLM/CosyVoice2-0.5B"],
                                "stt": ["FunAudioLLM/SenseVoiceSmall"]}},
    "elevenlabs": {"name": "ElevenLabs", "url": "https://api.elevenlabs.io/v1", "caps": {"tts", "stt"},
                   "key_url": "https://elevenlabs.io/app/settings/api-keys",
                   "suggest": {"tts": ["eleven_multilingual_v2", "eleven_v3", "eleven_flash_v2_5", "eleven_turbo_v2_5"],
                               "stt": ["scribe_v1"]}},
    "deepgram": {"name": "Deepgram", "url": "https://api.deepgram.com/v1", "caps": {"tts", "stt"},
                 "key_url": "https://console.deepgram.com",
                 "suggest": {"tts": ["aura-2-thalia-en", "aura-2-andromeda-en", "aura-2-apollo-en",
                                     "aura-2-arcas-en", "aura-2-helena-en", "aura-2-celeste-es", "aura-2-nestor-es"],
                             "stt": ["nova-3", "nova-2", "whisper-large"]}},
    "custom": {"name": "Custom (OpenAI-compatible URL)", "url": "", "caps": {"chat", "image", "tts", "stt"},
               "key_url": "", "suggest": {}},
}

ENGINE_DEFAULTS: dict[str, dict[str, Any]] = {
    **{cap: {"mode": "local", "provider": "openai", "model": "", "url": "", "voice": ""} for cap in CAPS},
    **{cap: {"mode": "inherit", "provider": "openai", "model": "", "url": "", "voice": ""} for cap in VIDEO_CAPS},
}


class CloudError(RuntimeError):
    pass


def key_name(provider: str) -> str:
    return f"provider:{provider}"


def clean_engines(raw: Any) -> dict[str, dict[str, Any]]:
    """Validate the ``engines`` setting: known capabilities, modes and providers only."""
    raw = raw if isinstance(raw, dict) else {}
    out: dict[str, dict[str, Any]] = {}
    for cap, default in ENGINE_DEFAULTS.items():
        entry = {**default, **(raw.get(cap) if isinstance(raw.get(cap), dict) else {})}
        base = VIDEO_CAPS.get(cap, cap)
        modes = {"local", "api", "inherit"} if cap in VIDEO_CAPS else {"local", "api"}
        if entry["mode"] not in modes:
            entry["mode"] = default["mode"]
        provider = PROVIDERS.get(entry["provider"])
        if provider is None or base not in provider["caps"]:
            entry["provider"] = "openai" if base in PROVIDERS["openai"]["caps"] else default["provider"]
        for field in ("model", "url", "voice"):
            entry[field] = str(entry.get(field) or "")[:300].strip()
        if entry["url"] and not entry["url"].startswith(("http://", "https://")):
            entry["url"] = ""
        out[cap] = {k: entry[k] for k in default}
    return out


def engine(cap: str) -> dict[str, Any]:
    """The effective engine for a capability; video_* entries may inherit."""
    engines = clean_engines(settings.load().get("engines"))
    entry = engines.get(cap) or engines[VIDEO_CAPS.get(cap, "chat")]
    if entry["mode"] == "inherit":
        entry = engines[VIDEO_CAPS[cap]]
    return entry


def base_url(entry: dict[str, Any]) -> str:
    if entry["provider"] == "custom":
        if not entry["url"]:
            raise CloudError("provider.custom_url_missing")
        return entry["url"].rstrip("/")
    return (entry["url"] or PROVIDERS[entry["provider"]]["url"]).rstrip("/")


def headers(provider: str, required: bool = True) -> dict[str, str]:
    key = keys.get(key_name(provider))
    if not key:
        if required and provider != "custom":
            raise CloudError(f"provider.key_missing:{PROVIDERS.get(provider, {}).get('name', provider)}")
        return {}
    if provider == "elevenlabs":
        return {"xi-api-key": key}
    if provider == "deepgram":
        return {"Authorization": f"Token {key}"}
    out = {"Authorization": f"Bearer {key}"}
    if provider == "gemini":
        out["x-goog-api-key"] = key
    if provider == "anthropic":
        out.update({"x-api-key": key, "anthropic-version": "2023-06-01"})
    if provider == "openrouter":
        out.update({"HTTP-Referer": "https://github.com/mrtoksik78/kanga", "X-Title": "Kanga"})
    return out


def target(cap: str) -> tuple[str, dict[str, str], str, dict[str, Any]]:
    """(base_url, headers, model, entry) for a capability that runs in the cloud."""
    entry = engine(cap)
    model = entry["model"] or next(iter(PROVIDERS[entry["provider"]]["suggest"].get(VIDEO_CAPS.get(cap, cap), [])), "")
    return base_url(entry), headers(entry["provider"]), model, entry


_models_cache: dict[str, tuple[float, list[str]]] = {}


def list_models(provider: str, url: str = "") -> list[str]:
    """Models a provider offers (live, from its /models endpoint), else suggestions."""
    info = PROVIDERS.get(provider)
    if info is None:
        return []
    base = (url or info["url"]).rstrip("/")
    cache_key = f"{provider}|{base}|{bool(keys.get(key_name(provider)))}"
    cached = _models_cache.get(cache_key)
    if cached and time.time() - cached[0] < 600:
        return cached[1]
    found: list[str] = []
    if base:
        try:
            response = requests.get(base + "/models", headers=headers(provider, required=False), timeout=10)
            if response.ok:
                data = response.json()
                items = data.get("data") if isinstance(data, dict) else data
                found = sorted({str(m.get("id") or m.get("model_id") or m.get("name") or "")
                                for m in items or [] if isinstance(m, dict)} - {""})
        except (requests.RequestException, ValueError):
            found = []
    if found:
        _models_cache[cache_key] = (time.time(), found)
    return found


def catalog() -> dict[str, Any]:
    """Providers for the UI (no secrets: only whether a key is stored)."""
    return {pid: {"name": p["name"], "url": p["url"], "caps": sorted(p["caps"]), "key_url": p["key_url"],
                  "suggest": p["suggest"], "voices": p.get("voices", []),
                  "has_key": bool(keys.get(key_name(pid)))} for pid, p in PROVIDERS.items()}
