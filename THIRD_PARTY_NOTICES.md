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
| [React](https://react.dev), [Vite](https://vitejs.dev), [Lucide](https://lucide.dev), react-markdown, highlight.js | UI | MIT / ISC / BSD-3 |

Language and image models are downloaded by the user from Hugging Face and remain under their authors' licenses (e.g. Qwen, Gemma, gpt-oss, Z-Image, FLUX.2 Klein, SDXL Turbo). Kanga does not ship model weights.

## Playwright and Chromium

- [Playwright for Python](https://github.com/microsoft/playwright-python) — Apache-2.0, © Microsoft Corporation.
- Chromium (Playwright build) — BSD-3-Clause and other open-source licences, © The Chromium Authors. Licence files ship inside `app/bin/browser`.
