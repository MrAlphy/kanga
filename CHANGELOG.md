# Changelog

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
