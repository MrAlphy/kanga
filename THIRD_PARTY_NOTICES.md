# Third-party notices

| Component | Used for | License |
|---|---|---|
| [llama.cpp](https://github.com/ggml-org/llama.cpp) | text & vision models (downloaded binaries) | MIT |
| [stable-diffusion.cpp](https://github.com/leejet/stable-diffusion.cpp) | image generation (downloaded binaries) | MIT |
| [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) | text-to-speech and speech recognition | Apache-2.0 |
| [ONNX Runtime](https://github.com/microsoft/onnxruntime) | via sherpa-onnx | MIT |
| [Piper voices](https://github.com/rhasspy/piper) | Turkish / English voices | MIT (voice data: see each model card) |
| [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M) | multi-speaker voices | Apache-2.0 |
| [Whisper](https://github.com/openai/whisper) | speech recognition models | MIT |
| [FastAPI](https://fastapi.tiangolo.com), [Uvicorn](https://www.uvicorn.org) | local API | MIT / BSD-3 |
| [cryptography](https://github.com/pyca/cryptography) | vault | Apache-2.0 / BSD |
| [pypdf](https://github.com/py-pdf/pypdf) | PDF text extraction | BSD-3 |
| [pywebview](https://pywebview.flowrl.com) | desktop window | BSD-3 |
| [FFmpeg](https://ffmpeg.org) (static build by [FFmpeg-Builds](https://github.com/FFmpeg-Builds/FFmpeg-Builds)) | video studio rendering, run as a separate program from `app/bin/ffmpeg` | GPL-3.0 (this build includes x264); licence text ships next to the binary, sources at ffmpeg.org |
| [Poppins](https://fonts.google.com/specimen/Poppins), [Anton](https://fonts.google.com/specimen/Anton), [Bebas Neue](https://fonts.google.com/specimen/Bebas+Neue) | video subtitles | SIL Open Font License 1.1 (texts in `assets/fonts`) |
| [MoneyPrinterTurbo](https://github.com/harry0703/MoneyPrinterTurbo) | inspiration for the video studio's feature set - no code is copied | MIT |
| [Open-Meteo](https://open-meteo.com) | the agent's weather tool (free API, no key) | CC BY 4.0 data |
| [Wikimedia Commons](https://commons.wikimedia.org) | documentary images, fetched on demand | each file under its own free licence (CC0, CC BY, CC BY-SA, public domain); Kanga keeps only licences that allow commercial use and lists author, licence and source with every video |
| [React](https://react.dev), [Vite](https://vitejs.dev), [Lucide](https://lucide.dev), react-markdown, highlight.js | UI | MIT / ISC / BSD-3 |

Language and image models are downloaded by the user from Hugging Face and remain under their authors' licenses (e.g. Qwen, Gemma, gpt-oss, Z-Image, FLUX.2 Klein, SDXL Turbo). Kanga does not ship model weights. Stock footage fetched from Pexels or Pixabay is subject to their licences; the creators are listed with every video in the gallery.

## Playwright and Chromium

- [Playwright for Python](https://github.com/microsoft/playwright-python) — Apache-2.0, © Microsoft Corporation.
- Chromium (Playwright build) — BSD-3-Clause and other open-source licences, © The Chromium Authors. Licence files ship inside `app/bin/browser`.
