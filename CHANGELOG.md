# Changelog

## [1.0.0] - 2026-11-28

### Video studio
- New **Video** page: subject → script → voice-over → footage → music → styled subtitles → MP4, with the full MoneyPrinterTurbo-style option set (script paragraphs and language, keyword generation, Pexels / Pixabay / gallery footage, random or sequential clips, ten transitions, clip length, up to five variants, voice, volume, rate, background music with ducking, font, colours, outline, size, position).
- Fully offline mode: AI images with Ken Burns motion when there is no stock-video key or no internet.
- Subtitles timed from the synthesized speech itself; Arabic, Hebrew, CJK, Thai, Devanagari and Cyrillic subtitles use matching system fonts.
- Scene editor: split a script into scenes, edit text and visual descriptions, pick gallery media, reorder, re-render. Every video is saved with its project and can be reopened from the gallery.

### Agent
- New tools: make_video (with live progress in the chat), ask_user (multiple-choice form with "decide for me"), speak, search_gallery, system_info.
- Questions asked in prose are turned into a proper form automatically.
- Per-tool on/off switches; older tool results are compacted so long runs stay inside the context.

### Context
- The Smart profile now uses the model's full trained context (it was capped at 64K) - e.g. Gemma 4 E4B gets 128K on an 8 GB GPU.
- Max-context profile picks whichever KV cache gives the most tokens and can extend beyond the trained length with YaRN (opt-in).
- Binary-searched context fitting, prompt-cache reuse, automatic conversation summaries, BM25 excerpts for documents larger than the context.

### Local or cloud, per engine
- Images, voice (OpenAI, ElevenLabs), speech recognition and stock footage can each use a cloud API; chat keeps its OpenAI-compatible option.
- API keys moved to an encrypted, write-only key store.
- LM Studio and Ollama import/backends removed: models come from Hugging Face, one by one.

### Interface
- 34 languages, right-to-left included; English on first launch, changeable in Settings.
- First-run wizard no longer installs models; it hands over to the Models page.
- Videos and audio play inline in chat; remote images in answers are shown as links (privacy).
- Seekable video playback (HTTP range requests) in the gallery.

## [0.9.0] - 2026-11-26

First public preview.

### Agent and browser
- Local AI agent: the model chooses tools by itself (web search, open/read pages, click, type, back, image generation, notes, calculator, clock) through llama.cpp function calling; every step is shown live in the chat.
- Shared browser: a real Chromium that lives on the drive (profile, bookmarks and logins stay on the drive). You browse in it, the agent works in its own tab while you watch; the Browser page shows the agent's view.
- Safety: the agent never types into password fields, never enters payment or personal data and never buys, signs up, posts or sends.

### Studio
- Chat with streaming, Markdown/code, personas, document attachments (PDF/DOCX/PPTX/XLSX/ODT/HTML/text/code), image understanding for vision models, read-aloud, dictation, hands-free voice mode, `/img` image generation inside a chat, export, pin, search, retry.
- Translation bridge for chat and image prompts: user language ⇄ model language, code/links/formatting protected, translation streamed block by block.
- Write: AI co-writer with 13 actions on a selection or the whole document, Markdown preview, save to gallery.
- Image: stable-diffusion.cpp `sd-server` with Z-Image Turbo, FLUX.2 Klein 4B and SDXL Turbo packs, styles, ratios, seeds, img2img, live preview.
- Voice: offline TTS (Piper Turkish/English, Kokoro) and Whisper speech recognition via sherpa-onnx; browser-side audio conversion (no ffmpeg on the drive).
- Translate page for text and documents in 20 languages.
- Gallery with favorites, search and zip export.

### Engine
- Optimizer that reads GGUF architecture (hybrid/SSM layers, sliding-window patterns, shared KV, MoE experts, vocabulary) and plans context length, KV cache precision and placement for the current PC; profiles Smartest / Longest memory / Fastest.
- Hugging Face search with per-file fit estimates computed from the remote GGUF header (HTTP range request) before download.
- Auxiliary files (vision projectors, MTP/draft heads) are never mistaken for chat models; projectors are installed alongside and kept on the CPU.
- Discrete-GPU pinning, GPU arbitration between text and image engines, crash-safe engine lifetimes.
- Downloads: resumable, SHA-256 verified, automatic retry with backoff, resumed after restart.
- LM Studio / Ollama detection and import; OpenAI-compatible API backend.

### Portable & private
- Single-folder layout for USB drives, 35 KB launcher, temp/cache/WebView profile kept on the drive, per-PC tuning profiles.
- Encrypted vault (AES-256-GCM, scrypt), auto-lock, lock screen.
- Drive tools: speed test, storage, FAT32 warning, live RAM/VRAM monitor, safe eject, clone Kanga to another USB drive.
- Loopback-only API with DNS-rebinding and cross-origin protection.
