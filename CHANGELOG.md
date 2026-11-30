# Changelog

## [1.0.0] - 2026-11-28

### Everyday polish
- **Ctrl+K** command palette: every page, a new chat, a documentary or a short, themes - in two keystrokes.
- Long renders show live progress on the Video icon and chime (with a ✓ in the window title) when they finish.
- Nothing is lost between pages: pages stay alive and drafts are saved to the drive as you type.
- API keys are added where they are used: the model button in chat, write and translate; stock keys in the video studio.
- Switching the interface language no longer flashes an empty screen.
- Weather falls back to a second free service when the first does not answer.

### Documentaries for YouTube
- **Documentary** mode next to short videos: 3-20 minutes, 16:9. The script is planned as chapters and each chapter is written with the story so far in mind, so small local models (Gemma 4 E4B) stay coherent; scripts can be edited with `## Chapter` lines.
- Cloud voices (Gemini, OpenAI, ElevenLabs, Deepgram...) record whole paragraphs instead of single sentences - far fewer requests on free tiers, automatic waiting on rate limits - and subtitles are timed by snapping sentence boundaries to the pauses in the speech. Gemini and OpenAI gpt-4o voices get a "documentary narrator" delivery hint.
- **Wikimedia Commons** as a footage source: freely licensed photos, maps and artworks per sentence, no key, only licences that allow commercial use; artist, licence and link are collected.
- A generated ambient music bed when no music is on the drive.
- **YouTube pack** with every video: title, description with chapter timestamps and credits, tags, `.srt` subtitles and a 1280x720 thumbnail with the title.
- A failed render keeps the script it already wrote.

### Video studio
- New **Video** page: subject → script → voice-over → footage → music → styled subtitles → MP4, with the full MoneyPrinterTurbo-style option set (script paragraphs and language, keyword generation, Pexels / Pixabay / gallery footage, random or sequential clips, ten transitions, clip length, up to five variants, voice, volume, rate, background music with ducking, font, colours, outline, size, position).
- Fully offline mode: AI images with Ken Burns motion when there is no stock-video key or no internet.
- Subtitles timed from the synthesized speech itself; Arabic, Hebrew, CJK, Thai, Devanagari and Cyrillic subtitles use matching system fonts.
- Scene editor: split a script into scenes, edit text and visual descriptions, pick gallery media, reorder, re-render. Every video is saved with its project and can be reopened from the gallery.

### Reliability
- Two requests starting the chat or image engine at once no longer kill each other's load ("'NoneType' object has no attribute 'poll'").
- Voices count as installed only when complete, and voice installs unpack atomically - a half-copied voice used to end the whole app.
- Translation bridge: requests are translated, not carried out; template fields like [Your Name] are translated too; English text with a Turkish name in it is no longer skipped.
- Models page: no more context / KV numbers to puzzle over - Kanga always picks the context itself; six recommendations for this PC with "Show all".
- The build falls back to cached engine downloads when the GitHub API refuses.

### Agent
- Rebuilt for small local models: 13 clear tools instead of 16, with routing rules and a one-call `research` tool (search, read the best pages in parallel, keep the passages that answer the question, list further results).
- Web pages are read over plain HTTPS (fast, no window); the shared Chromium is used only for clicking and typing, with a longer first start from USB sticks.
- Search: Wikipedia API always, optional Brave Search API key, DuckDuckGo / Bing fallbacks; results ranked by relevance with multilingual stems.
- Tool-call repair (aliases, JSON in strings, wrapped arguments) with precise error feedback; near-duplicate search guard; answers always in the user's language.
- New tools: make_video (live progress in the chat), ask_user (multiple-choice form with "decide for me"), speak, search_gallery, system_info. Questions asked in prose are turned into a form.
- Measured: 9/9 on a Turkish task set with Gemma 4 E4B (1-8 s per task) and Qwen3.5 9B.

### Context
- The Smart profile now uses the model's full trained context (it was capped at 64K) - e.g. Gemma 4 E4B gets 110K+ on an 8 GB GPU; free VRAM is measured right before loading so the model never spills to the CPU.
- Max-context profile picks whichever KV cache gives the most tokens and can extend beyond the trained length with YaRN (opt-in).
- Binary-searched context fitting, prompt-cache reuse, automatic conversation summaries, BM25 excerpts for documents larger than the context.

### Local or cloud, per engine
- Every capability - chat, images, voice, speech recognition and the video studio's script, voice and footage - offers the local engine first and a cloud provider right below it.
- 24 providers built in: OpenAI, Anthropic (Claude), Google Gemini, OpenRouter (hundreds of models), Groq, Mistral, DeepSeek, xAI, Hugging Face Inference, Together, Fireworks, Perplexity, Cerebras, SambaNova, DeepInfra, NVIDIA NIM, Qwen, Moonshot, Z.ai, Cohere, SiliconFlow, ElevenLabs, Deepgram and any OpenAI-compatible URL. Model lists are fetched live.
- Cloud voice and speech recognition: OpenAI, Google Gemini (30 voices), ElevenLabs (voices + Scribe), Deepgram (Aura + Nova), Groq, Mistral Voxtral, SiliconFlow or any OpenAI-compatible server.
- One key per provider in an encrypted, write-only key store.
- LM Studio and Ollama import/backends removed: models come from Hugging Face, one by one.

### Models
- First-run wizard recommends local models for this computer (with the cloud option right below) plus a voice in your language, speech recognition and image generation.
- Local catalogue grown to 61 verified models (Qwen3.5/3.6/3.8, Qwen3 and Qwen3-VL, Gemma 4 and 3, gpt-oss, Llama 3.x/4, Mistral / Ministral / Magistral / Devstral, Phi-4, DeepSeek-R1, GLM, Granite, Nemotron, SmolLM3, OLMo, Aya, translators). Split (multi-part) GGUF models install and run.
- 37 local voices in 25+ languages.
- Free VRAM is measured right before a model loads and the plan keeps headroom, so models never spill to the CPU (which cost 10-30x speed); token embeddings are counted in system RAM where llama.cpp keeps them.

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
