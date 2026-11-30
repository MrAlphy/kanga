# Contributing to Kanga

```powershell
uv venv --python 3.12; uv pip install -e ".[desktop,dev]"
cd web; npm ci; npm run dev        # UI with hot reload on :5173 (proxies /api to :8300)
.venv\Scripts\python -m kanga serve   # API on :8300, data in .portable/
```

## Rules of thumb

- **Portable first.** Never write outside `paths.ROOT`. New caches go under `data/`.
- **Nothing blocking on hot endpoints.** `/api/status` and `/api/events` are polled; probe slow things once and cache them.
- **Model files are hostile.** Treat every `.gguf` as untrusted input; use `gguf.is_chat_model()` before treating a file as a chat model.
- **Every UI string goes through `t()`** with both `en` and `tr` entries.
- **Errors are keys** (`area.reason`), translated as `error.area.reason` in the UI.
- `pytest` and `ruff check kanga tests scripts` must pass; add a test with every fix.
