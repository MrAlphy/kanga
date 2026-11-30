<div align="center">

<img src="assets/icon.png" width="96" alt="Kanga" />

# Kanga

**Your private AI studio in your pocket.**
Chat · Agent · Browse · Write · Paint · Speak · Translate — from a USB stick, on any Windows PC, with nothing to install.

[![CI](https://github.com/kanga-ai/kanga/actions/workflows/ci.yml/badge.svg)](https://github.com/kanga-ai/kanga/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/kanga-ai/kanga?color=8b7cff)](https://github.com/kanga-ai/kanga/releases)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Offline](https://img.shields.io/badge/runs-100%25%20offline-22d3ee)

[**Download**](https://github.com/kanga-ai/kanga/releases/latest) · [How it works](#how-it-works) · [Türkçe](README.tr.md)

<img src="docs/screenshots/chat.png" alt="Kanga chat" width="900" />

</div>

---

Unzip Kanga onto a USB drive, plug it into any Windows 10/11 PC, double-click **Kanga.exe**. Kanga looks at that computer's GPU, picks the smartest model that fits, tunes it for the longest context the hardware allows — and everything you create stays on the drive, optionally encrypted.

## What's inside

| | |
|---|---|
| 💬 **Chat** | Any GGUF model from Hugging Face, streaming answers, Markdown & code, document Q&A (PDF, DOCX, PPTX, XLSX, code…), image understanding with vision models, personas, voice input and read-aloud, hands-free voice mode, `/img` to paint inside a chat. |
| 🤖 **Agent + browser** | A local AI agent that picks its own tools — web search, a real Chromium on the drive (open, read, click, type), image generation, notes, calculator — and shows every step live. You and the AI share the same browser; your logins and bookmarks stay on the stick. It never types passwords or payment data and never buys, signs up, posts or sends. |
| 🌍 **Translation bridge** | Small local models think best in English. Flip one switch: your message is translated for the model and the answer streams back in your language — code blocks, links and formatting untouched. Works for image prompts too. |
| ✍️ **Write** | Distraction-free editor with an AI co-writer: improve, shorten, expand, formal/casual, simplify, bullets, continue, titles, e-mail, social post, translate, or any custom instruction — on a selection or the whole text. |
| 🎨 **Image** | stable-diffusion.cpp on your GPU: Z-Image Turbo, FLUX.2 Klein, SDXL Turbo and 100+ recipes. Prompts in your language, one-click prompt enhancement, style presets, aspect ratios, seeds, img2img, live preview. |
| 🗣️ **Voice** | Offline neural voices (Turkish, English, Kokoro 100+ voices) and Whisper Turbo speech recognition in 99 languages — dictate, transcribe files, translate recordings. |
| 🖼️ **Gallery** | Every image, recording, transcript and document in one searchable place on the drive. Favorites, zip export. |
| 🔐 **Encrypted vault** | AES-256-GCM with a scrypt-derived key. Lose the stick, keep your secrets. Auto-lock, change password, no backdoor. |
| 🧠 **Model hub** | Search all of Hugging Face. For every file Kanga reads the real architecture *before downloading* (HTTP range request on the GGUF header) and shows how it will run on *this* PC: fully on GPU, MoE experts in RAM, or too big — with the exact context length you'll get. Import models you already have in LM Studio or Ollama, or use those apps (and any OpenAI-compatible API) directly. |
| 💾 **Drive tools** | Speed test, storage breakdown, FAT32 warning, safe eject, and **"Make another Kanga drive"** — clone the studio onto a friend's USB stick. |

## The optimizer: maximum intelligence × maximum context

Most launchers pick a fixed context and hope. Kanga computes it:

- reads layers, KV heads, head sizes, vocabulary, sliding-window patterns, hybrid (SSM / linear-attention) layouts and MoE expert counts from the GGUF header;
- budgets VRAM for weights + KV cache + compute buffers + logits buffer;
- keeps every layer on the GPU when possible, then chooses **F16 → Q8 → Q4** KV cache only as far as needed to reach a long context;
- puts MoE experts in system RAM when the model is bigger than VRAM, so 20B+ models run on 8 GB cards;
- pins the discrete GPU (integrated GPUs are never mixed in) and keeps vision encoders on the CPU so the language model gets every byte;
- remembers measured speed per computer — the same drive adapts to every PC it is plugged into.

Example on an RTX 4060 Laptop (8 GB): Qwen3.5 9B fully on GPU at 32K context (Q8 KV), gpt-oss 20B at 64K with experts in RAM.

## Quick start

1. Download `Kanga-x.y.z-portable-win64.zip` from [Releases](https://github.com/kanga-ai/kanga/releases/latest).
2. Unzip it onto a USB 3 drive formatted as **exFAT or NTFS** (FAT32 can't hold model files over 4 GB).
3. Run `Kanga.exe`. The setup wizard does the rest.

> Running from an internal disk works exactly the same — Kanga only ever writes inside its own folder.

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
    P --> S[sd-server<br/>image]
    P --> V[sherpa-onnx<br/>TTS & Whisper]
    P --> D[(drive: models/ · data/<br/>AES-256 vault)]
    W[Web UI · React] <--> P
```

| Path | |
|---|---|
| `kanga/optimizer.py` | memory model and plan selection |
| `kanga/gguf.py` | GGUF header reader (local files and remote range requests) |
| `kanga/hub.py` | Hugging Face search, ranking, installs, LM Studio / Ollama import |
| `kanga/engines/` | llama.cpp, stable-diffusion.cpp, sherpa-onnx, GPU arbitration |
| `kanga/vault.py`, `store.py` | encryption and on-drive storage |
| `kanga/chat.py`, `translate.py` | conversations and the translation bridge |
| `web/` | the interface (English & Turkish) |
| `launcher/Kanga.cs` | the 35 KB launcher, compiled with the `csc.exe` that ships with Windows |

## Privacy & security

Kanga never phones home. The API listens on `127.0.0.1` only, rejects foreign `Host` headers (DNS rebinding) and cross-site writes, downloads are SHA-256 verified, and API keys are masked in the UI. Network access is used only for what you ask for: model downloads and, if you choose, a cloud API. See [SECURITY.md](SECURITY.md).

## Credits

Kanga is MIT licensed and stands on the shoulders of [llama.cpp](https://github.com/ggml-org/llama.cpp), [stable-diffusion.cpp](https://github.com/leejet/stable-diffusion.cpp), [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx), [Piper](https://github.com/rhasspy/piper) voices, [Whisper](https://github.com/openai/whisper) and the model authors on Hugging Face. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
