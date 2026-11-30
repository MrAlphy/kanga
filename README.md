<div align="center">

<img src="assets/icon.png" width="96" alt="Kanga" />

# Kanga

**Your private AI studio in your pocket.**<br/>
Chat · Agent · Video · Images · Voice · Translate · Browse — from a USB stick, on any Windows PC, with nothing to install.

[![CI](https://github.com/kanga-ai/kanga/actions/workflows/ci.yml/badge.svg)](https://github.com/kanga-ai/kanga/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/kanga-ai/kanga?color=8b7cff)](https://github.com/kanga-ai/kanga/releases)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Offline](https://img.shields.io/badge/runs-100%25%20offline-22d3ee)
![Languages](https://img.shields.io/badge/UI-34%20languages-ff7ab6)

[**Download**](https://github.com/kanga-ai/kanga/releases/latest) · [Features](#whats-inside) · [How it works](#how-it-works) · [Türkçe](README.tr.md)

<img src="docs/screenshots/chat.png" alt="Kanga" width="900" />

</div>

---

Unzip Kanga onto a USB drive, plug it into any Windows 10/11 PC and double-click **Kanga.exe**. No installer, no admin rights, no Python, no drivers to add — the AI engines, the interface, a browser and ffmpeg all live on the drive. Kanga reads the computer's GPU, tunes every model for the **most intelligence with the most context** that hardware allows, and keeps everything you create on the drive, optionally encrypted.

Everything runs locally by default. Every engine can also be switched to a cloud API of your choice — one by one.

## What's inside

| | |
|---|---|
| 💬 **Chat** | Any GGUF model from Hugging Face. Streaming answers, Markdown & code, document Q&A (PDF, DOCX, PPTX, XLSX, code…), vision models, personas, dictation, read-aloud, hands-free voice mode, `/img` to paint inside a chat. Long chats are summarised automatically and long documents are searched (BM25) instead of truncated. |
| 🤖 **Agent** | A local agent built to work well even with small models: one-call research (search + read the best pages + keep the relevant passages), page reading without a browser window, a real browser for clicking and typing, weather, images, **videos**, speech, notes, your gallery, this PC's hardware, a calculator. Every step is shown live. When a request is missing details it asks with a short form; "decide for me" is always one click away. Never types passwords or payment data, never buys, signs up, posts or sends. |
| 🎬 **Video studio** | Subject → script → voice-over → footage → music → styled subtitles → MP4. The full MoneyPrinterTurbo-style workflow (script & keyword generation, Pexels / Pixabay / your own media, clip order, transitions, clip length, several variants, voice, volume, rate, background music, font, colour, outline, position) — **plus** fully offline mode with AI images and Ken Burns motion, subtitles timed from the speech itself, and a scene editor: reopen any video from the gallery, rewrite a line, swap a shot, render again. |
| 🎨 **Images** | stable-diffusion.cpp on your GPU: Z-Image Turbo, FLUX.2 Klein, SDXL Turbo and 100+ recipes. Prompts in your language, prompt enhancement, styles, ratios, seeds, img2img, live preview. |
| 🗣️ **Voice** | Offline neural voices (Piper, Kokoro) and Whisper Turbo speech recognition in 99 languages — dictate, transcribe files, translate recordings. |
| 🌍 **Translation bridge** | Small local models think best in English. One switch translates your messages for the model and streams the answer back in your language — code, links and formatting untouched. Works for image and video prompts too. |
| 🌐 **Browser** | A real Chromium on the drive that you and the agent share. Bookmarks and logins stay on the stick; watch the agent's view live. |
| ✍️ **Write** | An editor with an AI co-writer: improve, shorten, expand, change tone, summarise, continue, titles, e-mail, social post, translate or any instruction. |
| 🖼️ **Gallery** | Every image, video, recording, transcript and document in one searchable place on the drive. Favourites, zip export, reopen videos in the editor. |
| 🧠 **Model hub** | 61 curated models (Qwen, Gemma, gpt-oss, Llama, Mistral, Phi, DeepSeek, GLM, Granite…) ranked for *your* PC on first start, or search all of Hugging Face and install with one click - split models included. Kanga reads each file's real architecture *before downloading* (HTTP range request on the GGUF header) and shows how it will run on *this* PC — fully on GPU, MoE experts in RAM, or too big — with the exact context you'll get. |
| ☁️ **Local or cloud, per engine** | Every capability shows the local engine first and a cloud provider right below it - chat, images, voice, speech recognition, and the video studio's script, voice and footage separately. 24 providers built in (OpenAI, Claude, Gemini, OpenRouter with hundreds of models, Groq, Mistral, DeepSeek, xAI, Hugging Face, Together, Fireworks, Perplexity, Cerebras, Qwen, Kimi, GLM, Cohere, ElevenLabs, Deepgram… or any OpenAI-compatible URL; voices from OpenAI, Gemini, ElevenLabs, Deepgram, Groq…), model lists fetched live. Keys are write-only and encrypted by the vault. |
| 🔐 **Encrypted vault** | AES-256-GCM, scrypt-derived key. Chats, gallery, documents and API keys. Auto-lock, change password, no backdoor. |
| 🌐 **34 languages** | English, Türkçe, Deutsch, Français, Español, Português, Italiano, Nederlands, Polski, Čeština, Română, Magyar, Ελληνικά, Svenska, Dansk, Suomi, Norsk, Русский, Українська, Azərbaycan, العربية, فارسی, עברית, اردو, हिन्दी, বাংলা, Indonesia, Melayu, Tiếng Việt, ไทย, 日本語, 한국어, 简体中文, 繁體中文 — right-to-left included. |
| 💾 **Drive tools** | Speed test, storage breakdown, FAT32 warning, safe eject and "make another Kanga drive". Plug the stick in and a desktop shortcut appears. |

## Maximum intelligence × maximum context

Most launchers pick a fixed context and hope. Kanga computes it for every model on every PC:

- reads layers, KV heads, head sizes, vocabulary, **sliding-window** patterns, hybrid (SSM / linear-attention) layouts and MoE expert counts from the GGUF header;
- budgets VRAM for weights + KV cache + compute buffers + logits buffer - measuring what other programs hold on the GPU right before loading - and binary-searches the largest context that fits with headroom, so the model never spills out of VRAM;
- **Smart**: the model's full trained context with a lossless or near-lossless KV cache (F16 → Q8; Q4 only to reach a useful minimum);
- **Max context**: whichever cache type gives the most tokens, optionally **beyond the trained length with YaRN** (up to 4×);
- sliding-window layers only ever hold their window — Gemma 4 E4B gets **110K+** on an 8 GB GPU (≈200K with YaRN);
- MoE experts go to system RAM when the model is bigger than VRAM, so 20B+ models run on 8 GB cards;
- the discrete GPU is pinned (integrated GPUs are never mixed in) and vision encoders stay on the CPU;
- prompt-cache reuse, automatic conversation summaries and relevance-ranked document excerpts keep long sessions fast;
- measured speed is remembered per computer — the same drive adapts to every PC it is plugged into.

## Quick start

1. Download `Kanga-x.y.z-portable-win64.zip` from [Releases](https://github.com/kanga-ai/kanga/releases/latest).
2. Unzip it onto a USB 3 drive formatted as **exFAT or NTFS** (FAT32 can't hold model files over 4 GB).
3. Run `Kanga.exe`, pick your language, then open **Models** and install what you like from Hugging Face.

> Kanga ships without models on purpose — you choose exactly what goes on your drive. Running from an internal disk works the same: Kanga only ever writes inside its own folder.

### Build from source

```powershell
git clone https://github.com/kanga-ai/kanga.git; cd kanga
uv venv --python 3.12; uv pip install -e ".[desktop,dev]"
cd web; npm ci; npm run build; cd ..
.venv\Scripts\python -m kanga          # desktop window
.venv\Scripts\python -m kanga serve    # http://127.0.0.1:8300
powershell -File scripts\build_portable.ps1 -Zip   # the portable drive image
```

## How it works

```mermaid
flowchart LR
    U[Kanga.exe] --> P[embedded Python · FastAPI]
    P --> L[llama.cpp server<br/>text & vision]
    P --> S[sd-server<br/>images]
    P --> V[sherpa-onnx<br/>TTS & Whisper]
    P --> F[ffmpeg<br/>video]
    P --> B[Chromium<br/>agent browser]
    P --> D[(drive: models/ · data/<br/>AES-256 vault)]
    W[Web UI · React] <--> P
```

| Path | |
|---|---|
| `kanga/optimizer.py` | memory model and plan selection |
| `kanga/gguf.py` | GGUF header reader (local files and remote range requests) |
| `kanga/hub.py` | Hugging Face search, ranking and one-click installs |
| `kanga/agent.py`, `browser.py` | the tool-calling agent and the shared browser |
| `kanga/video.py` | the video studio: script, speech timing, footage, ffmpeg graphs, subtitles |
| `kanga/providers.py`, `keys.py` | local-or-cloud engines and the encrypted key store |
| `kanga/engines/` | llama.cpp, stable-diffusion.cpp, sherpa-onnx, GPU arbitration |
| `kanga/chat.py`, `translate.py` | conversations, summaries, document excerpts, translation bridge |
| `kanga/vault.py`, `store.py` | encryption and on-drive storage |
| `web/` | the interface (34 languages) |
| `launcher/Kanga.cs` | the 35 KB launcher, compiled with the `csc.exe` that ships with Windows |

## Privacy & security

Kanga never phones home. The API listens on `127.0.0.1` only, rejects foreign `Host` headers (DNS rebinding) and cross-site writes, downloads are SHA-256 verified, API keys never leave the server (the UI only sees `••••1234`), remote images in chat are not auto-loaded, and the agent refuses to type into password fields. Network access is used only for what you ask for: model downloads, web search and pages for the agent, stock footage, and any cloud API you switch on. See [SECURITY.md](SECURITY.md).

## Credits

Kanga is MIT licensed and stands on the shoulders of [llama.cpp](https://github.com/ggml-org/llama.cpp), [stable-diffusion.cpp](https://github.com/leejet/stable-diffusion.cpp), [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx), [FFmpeg](https://ffmpeg.org), [Playwright](https://playwright.dev) / Chromium, [Piper](https://github.com/rhasspy/piper) voices, [Whisper](https://github.com/openai/whisper) and the model authors on Hugging Face. The video studio's feature set is inspired by [MoneyPrinterTurbo](https://github.com/harry0703/MoneyPrinterTurbo) (MIT) and re-implemented from scratch to run offline. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
