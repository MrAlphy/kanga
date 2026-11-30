<div align="center">

<img src="assets/icon.png" width="96" alt="Kanga" />

# Kanga

**Your private AI studio, on a USB stick.**<br/>
Chat · Agent · Documentaries & Shorts · Images · Voice · Translate · Browse<br/>
Windows, macOS and Linux. Plug it in and double-click. Nothing to install, nothing leaves the drive.

[![CI](https://github.com/MrAlphy/kanga/actions/workflows/ci.yml/badge.svg)](https://github.com/MrAlphy/kanga/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/MrAlphy/kanga?color=8b7cff)](https://github.com/MrAlphy/kanga/releases)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Runs offline](https://img.shields.io/badge/runs-offline-22d3ee)
![Languages](https://img.shields.io/badge/UI-34%20languages-ff7ab6)

[**⬇ Download**](https://github.com/MrAlphy/kanga/releases/latest) · [What it does](#what-you-can-do) · [Documentaries](#make-a-documentary-for-youtube) · [FAQ](#faq) · [Türkçe](README.tr.md)

<img src="docs/demo.gif" alt="Kanga in action: chat, video studio, gallery, 34 languages" width="900" />

<sub>▶ <a href="docs/promo.mp4">Watch the 70-second film (1080p, with sound)</a></sub>


</div>

---

Kanga puts a complete AI studio on a USB drive: the AI models, the engines that run them, the interface, a web browser and a video renderer. Plug the drive into a Windows PC, a Mac or a Linux computer, double-click the launcher, and you are working - no installer, no admin rights, no account, no subscription.

It reads the computer's graphics card and tunes every model for that machine, so the same drive runs well on a gaming laptop and on an office PC. Everything you make stays on the drive, optionally encrypted. Any part can also use a cloud AI of your choice (OpenAI, Claude, Gemini and 20 more) - one switch per feature.

## What you can do

<table>
<tr>
<td width="33%" valign="top">

### 💬 Ask, write, understand
A ChatGPT-style assistant that runs on the PC itself. Drop in a PDF, a contract or a spreadsheet and ask about it. Talk instead of typing, have answers read aloud, write and polish texts in any of 34 languages.

</td>
<td width="33%" valign="top">

### 🎬 Make videos for YouTube
Type a topic. Kanga writes a documentary chapter by chapter, narrates it, finds freely licensed photos, adds music and subtitles, and hands you the MP4 **plus** title, description, chapters, credits, `.srt` and a thumbnail. Shorts and Reels too.

</td>
<td width="33%" valign="top">

### 🤖 Let the agent do it
"What's the weather in Istanbul tomorrow?", "Summarise this page", "Make me a video about the Moon". The agent picks its tools - web research, a real browser, weather, images, video, notes - and shows every step.

</td>
</tr>
</table>

## Screenshots

<table>
<tr>
<td><img src="docs/screenshots/chat.png" alt="Chat" /><br/><sub><b>Chat</b> - documents, voice, translation bridge</sub></td>
<td><img src="docs/screenshots/video.png" alt="Video studio" /><br/><sub><b>Video studio</b> - documentaries and shorts</sub></td>
</tr>
<tr>
<td><img src="docs/screenshots/gallery.png" alt="Gallery" /><br/><sub><b>Gallery</b> - everything you made, on the drive</sub></td>
<td><img src="docs/screenshots/models.png" alt="Models" /><br/><sub><b>Models</b> - picked and tuned for this PC</sub></td>
</tr>
<tr>
<td><img src="docs/screenshots/image.png" alt="Images" /><br/><sub><b>Images</b> - on your graphics card</sub></td>
<td><img src="docs/screenshots/settings.png" alt="Settings" /><br/><sub><b>Settings</b> - 34 languages, local or cloud per feature</sub></td>
</tr>
</table>

## Make a documentary for YouTube

1. **Video → Documentary**, type a topic ("The story of Cappadocia's fairy chimneys"), pick the length (3-20 min) and language.
2. Choose who writes and who speaks - for example **Gemma 4 E4B** on this PC for the script and **Google Gemini** for the voice (a free key from AI Studio), or everything offline with a local voice.
3. Press **Generate**. Kanga:
   - plans the chapters, then writes each one with the story so far in mind - so even small local models stay coherent over a long script;
   - records the narration in a few long takes (cloud free tiers allow only a few requests a minute; Kanga waits out rate limits on its own) and times every subtitle from the pauses in the speech;
   - illustrates every sentence: Wikimedia Commons photos, maps and artworks (only licences that allow monetised use, attribution collected for you), Pexels / Pixabay stock video with a free key, or images painted by a local model;
   - adds slow camera moves, fades, a music bed (yours, or one generated on the spot - nothing to license) that ducks under the voice, and styled subtitles;
4. You get the **MP4** and a **YouTube pack**: title, description with chapter timestamps and image credits, tags, subtitles (`.srt`) and a 1280×720 thumbnail with the title on it. Reopen any video in the scene editor to change a sentence or a shot and render again.

<img src="docs/screenshots/documentary.jpg" alt="A finished documentary with its YouTube pack" width="900" />

## Features

| | |
|---|---|
| 💬 **Chat** | Any GGUF model from Hugging Face. Streaming answers, Markdown & code, document Q&A (PDF, DOCX, PPTX, XLSX, code…), vision models, personas, dictation, read-aloud, hands-free voice mode, `/img` to paint inside a chat. Long chats are summarised automatically and long documents are searched (BM25) instead of truncated. |
| 🤖 **Agent** | Built to work well even with small models: one-call research (search + read the best pages + keep the relevant passages), page reading without a browser window, a real browser for clicking and typing, weather, images, **videos**, speech, notes, your gallery, this PC's hardware, a calculator. Asks with a short form when details are missing. Never types passwords or payment data, never buys, signs up, posts or sends. |
| 🎬 **Video studio** | Shorts (9:16) and documentaries (16:9, 3-20 min): script & keyword generation, chapters, Wikimedia Commons / Pexels / Pixabay / AI images / your gallery, clip order, transitions, several variants, voice, rate, volume, music with ducking, fonts, colours, outline, position, scene editor, YouTube pack. Feature set inspired by MoneyPrinterTurbo, rebuilt to run offline. |
| 🎨 **Images** | stable-diffusion.cpp on your GPU: Z-Image Turbo, FLUX.2 Klein, SDXL Turbo and 100+ recipes. Prompts in your language, prompt enhancement, styles, ratios, seeds, img2img, live preview. |
| 🗣️ **Voice** | Offline neural voices (Piper, Kokoro - 37 voices, 25+ languages) and Whisper Turbo speech recognition in 99 languages. Cloud voices: Gemini (30), OpenAI, ElevenLabs, Deepgram, Groq and more. |
| 🌍 **Translation bridge** | Small local models think best in English. One switch translates your messages for the model and the answers back - code, links and template fields handled correctly. |
| 🌐 **Browser** | A real Chromium on the drive that you and the agent share; watch the agent's view live. |
| ✍️ **Write** | An editor with an AI co-writer: improve, shorten, expand, change tone, summarise, continue, titles, e-mail, social post, translate. |
| 🧠 **Models** | Six picks for *this* PC on first start, 61 curated models, or all of Hugging Face - split models included. Kanga reads each file's architecture *before downloading* and measures free graphics memory before loading, so models never spill out and slow to a crawl. |
| ☁️ **Local or cloud, per feature** | Every feature shows the local engine first and a cloud provider right below it. 24 providers built in (OpenAI, Claude, Gemini, OpenRouter, Groq, Mistral, DeepSeek, xAI, Hugging Face, Together, Perplexity, Qwen, Kimi, GLM, Cohere, ElevenLabs, Deepgram… or any OpenAI-compatible URL). |
| ⌨️ **Ctrl+K** | A command palette: jump to any page or start a chat, a documentary or a short in two keystrokes. Long jobs show live progress in the sidebar and chime when they finish. |
| 🔐 **Encrypted vault** | AES-256-GCM with a scrypt-derived key for chats, gallery, documents and API keys. Auto-lock, no backdoor. |
| 🌐 **34 languages** | English, Türkçe, Deutsch, Français, Español, Português, Italiano, Nederlands, Polski, Čeština, Română, Magyar, Ελληνικά, Svenska, Dansk, Suomi, Norsk, Русский, Українська, Azərbaycan, العربية, فارسی, עברית, اردو, हिन्दी, বাংলা, Indonesia, Melayu, Tiếng Việt, ไทย, 日本語, 한국어, 简体中文, 繁體中文 - right-to-left included. |
| 💾 **Drive tools** | Speed test, storage breakdown, FAT32 warning, safe eject, "make another Kanga drive". |

## Quick start

1. Download the file for your computer from [Releases](https://github.com/MrAlphy/kanga/releases/latest):

   | System | Download | Start |
   |---|---|---|
   | Windows 10 / 11 (64-bit) | `Kanga-x.y.z-portable-win64.zip` | double-click **Kanga.exe** |
   | macOS 13+ on Apple Silicon (M1-M5) | `Kanga-x.y.z-portable-macos-arm64.zip` | right-click **Kanga.command** → **Open** (first time only) |
   | Linux x64 (Ubuntu 22.04+, Fedora, Mint…) | `Kanga-x.y.z-portable-linux-x64.tar.gz` | double-click **Kanga.sh** or run `./Kanga.sh` |

2. Unpack it onto a USB 3 drive formatted as **exFAT** (works on all three systems; FAT32 cannot hold files over 4 GB) - or onto the computer's own disk.
3. Start it, pick your language, and install a recommended model - the first start suggests the best ones for that computer.

> The apps are not code-signed. **Windows** may show a SmartScreen notice the first time: **More info → Run anyway**. **macOS** asks once whether to open an app from the internet: right-click **Kanga.command → Open → Open**. On **Linux** the agent's browser needs the usual desktop libraries (present on desktop installs; on minimal systems: `sudo apt install libnss3 libgbm1 libasound2`), and GPU acceleration uses Vulkan (`libvulkan1`, installed with most graphics drivers).

### What PC do I need?

| | Works | Comfortable |
|---|---|---|
| System | Windows 10/11 64-bit · macOS 13+ (Apple Silicon) · Linux x64 | Windows 11, macOS 14+, a recent Linux |
| Memory | 8 GB | 16 GB+ |
| Graphics | none (CPU only, slower) | a GPU with 6-8 GB+ (NVIDIA, AMD, Intel via Vulkan) or an Apple Silicon Mac with 16 GB+ (Metal) |
| Drive | USB 3, 16 GB | fast USB 3.2 / SSD stick, 64 GB+ |

Measured on an RTX 4060 laptop (8 GB): Gemma 4 E4B answers at about 50 tokens a second, Qwen3.5 9B at about 40.

## FAQ

**Does it need the internet?** No. Chat, writing, voice, images and offline videos run without a connection. The internet is used only for what you ask for: downloading models, web research, stock footage, and any cloud AI you switch on.

**Is it free?** Yes, MIT licensed. Local models cost nothing to run. Cloud providers bill you directly if you choose to use them.

**Where is my data?** In the `data` folder on the drive, nowhere else. Turn on the vault to encrypt it.

**Can I use the videos commercially?** Your scripts, narration and AI images are yours. Wikimedia Commons images are filtered to licences that allow commercial use; keep the credits Kanga puts in the description. Pexels / Pixabay footage is free to use under their licences.

**Which model should I install?** The one marked *Best for you* on the Models page. Gemma 4 E4B is a great all-rounder (it also understands images); Qwen3.5 9B is stronger at reasoning if your GPU has 8 GB.

## Build from source

```powershell
git clone https://github.com/MrAlphy/kanga.git; cd kanga
uv venv --python 3.12; uv pip install -e ".[desktop,dev]"
cd web; npm ci; npm run build; cd ..
.venv\Scripts\python -m kanga          # desktop window
.venv\Scripts\python -m kanga serve    # http://127.0.0.1:8300
powershell -File scripts\build_portable.ps1 -Zip   # the portable drive image
```

## How it works

```mermaid
flowchart LR
    U[Kanga.exe / .command / .sh] --> P[embedded Python · FastAPI]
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
| `kanga/agent.py`, `webread.py`, `browser.py` | the tool-calling agent, page reading and the shared browser |
| `kanga/video.py`, `documentary.py` | the video studio and long-form production (chapters, batched narration, Commons, YouTube pack) |
| `kanga/providers.py`, `cloud.py`, `keys.py` | local-or-cloud engines and the encrypted key store |
| `kanga/engines/` | llama.cpp, stable-diffusion.cpp, sherpa-onnx, GPU arbitration |
| `kanga/chat.py`, `translate.py` | conversations, summaries, document excerpts, translation bridge |
| `kanga/vault.py`, `store.py` | encryption and on-drive storage |
| `web/` | the interface (34 languages) |
| `launcher/Kanga.cs`, `launcher/Kanga.sh` | the launchers: a 35 KB Windows exe (built with the `csc.exe` that ships with Windows) and one shell script for macOS and Linux |
| `scripts/build_portable.ps1`, `build_portable.py` | the portable builds (Windows; macOS and Linux) - the GitHub workflow builds and starts each one on a real machine |

## Privacy & security

Kanga never phones home. The API listens on `127.0.0.1` only, rejects foreign `Host` headers (DNS rebinding) and cross-site writes, downloads are SHA-256 verified, API keys never leave the server (the UI only sees `••••1234`), remote images in chat are not auto-loaded, and the agent refuses to type into password fields. See [SECURITY.md](SECURITY.md).

## Credits

Kanga is MIT licensed and stands on the shoulders of [llama.cpp](https://github.com/ggml-org/llama.cpp), [stable-diffusion.cpp](https://github.com/leejet/stable-diffusion.cpp), [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx), [FFmpeg](https://ffmpeg.org), [Playwright](https://playwright.dev) / Chromium, [Piper](https://github.com/rhasspy/piper) voices, [Whisper](https://github.com/openai/whisper), [Wikimedia Commons](https://commons.wikimedia.org) and the model authors on Hugging Face. The video studio's feature set is inspired by [MoneyPrinterTurbo](https://github.com/harry0703/MoneyPrinterTurbo) (MIT) and re-implemented from scratch to run offline. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
