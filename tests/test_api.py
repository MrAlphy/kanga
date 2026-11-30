import hashlib
import threading
import time
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

import pytest
from fastapi.testclient import TestClient

from kanga import downloads, hub, usb
from kanga.api import app
from kanga.engines import llm


@pytest.fixture
def client():
    return TestClient(app, base_url="http://127.0.0.1:8300")


def test_health(client):
    assert client.get("/api/health").json()["app"] == "Kanga"


def test_host_and_origin_guards(client):
    assert client.get("/api/health", headers={"host": "evil.example"}).status_code == 403
    assert client.post("/api/settings", json={}, headers={"origin": "https://evil.example"}).status_code == 403
    ok = client.post("/api/settings", json={"theme": "dark"}, headers={"origin": "http://localhost:8300"})
    assert ok.status_code == 200 and ok.json()["theme"] == "dark"


def test_api_keys_never_leave_the_server(client):
    client.post("/api/settings", json={"provider:anthropic": "sk-ant-1234567890", "pexels_key": "px-abcdef",
                                       "openai_key": "sk-legacy-9999"})
    assert not any("key" in k for k in client.get("/api/settings").json())
    masked = client.get("/api/keys").json()
    assert masked["provider:anthropic"] == "••••7890" and masked["pexels_key"] == "••••cdef"
    assert masked["provider:openai"] == "••••9999"  # the old name maps to the provider key
    from kanga import cloud, keys

    assert keys.get("provider:anthropic") == "sk-ant-1234567890"
    assert cloud.headers("anthropic")["x-api-key"] == "sk-ant-1234567890"
    client.post("/api/settings", json={"provider:anthropic": "••••7890"})  # a masked value never overwrites
    assert keys.get("provider:anthropic") == "sk-ant-1234567890"
    assert client.get("/api/cloud").json()["providers"]["anthropic"]["has_key"] is True
    client.post("/api/settings", json={"provider:anthropic": "", "pexels_key": "", "provider:openai": ""})
    assert "provider:anthropic" not in client.get("/api/keys").json()


def test_engines_are_validated_per_capability(client):
    saved = client.post("/api/settings", json={"engines": {
        "chat": {"mode": "api", "provider": "groq", "model": "llama-3.3-70b-versatile"},
        "image": {"mode": "api", "provider": "anthropic"},          # Claude makes no images -> fallback
        "video_voice": {"mode": "api", "provider": "elevenlabs", "voice": "abc"},
        "tts": {"mode": "weird"}, "nonsense": {"mode": "api"}}}).json()["engines"]
    assert saved["chat"] == {**saved["chat"], "mode": "api", "provider": "groq", "model": "llama-3.3-70b-versatile"}
    assert saved["image"]["provider"] == "openai" and saved["tts"]["mode"] == "local" and "nonsense" not in saved
    assert saved["video_script"]["mode"] == "inherit" and saved["video_voice"]["provider"] == "elevenlabs"
    from kanga import cloud

    assert cloud.engine("video_script")["provider"] == "groq"  # inherits the chat engine
    assert cloud.base_url(cloud.engine("chat")) == "https://api.groq.com/openai/v1"
    client.post("/api/settings", json={"engines": {cap: {"mode": "local"} for cap in ("chat", "image", "tts")}})
    client.post("/api/settings", json={"engines": {"video_voice": {"mode": "inherit"}}})


def test_settings_reject_invalid_values(client):
    before = client.get("/api/settings").json()
    after = client.post("/api/settings", json={"llm_profile": "huge", "theme": 5, "ui_language": 7}).json()
    assert after["llm_profile"] == before["llm_profile"] and after["theme"] == before["theme"]
    assert after["ui_language"] == before["ui_language"]


def test_chat_crud_and_export(client):
    chat = client.post("/api/chats", json={"persona": "coder"}).json()
    assert client.get(f"/api/chats/{chat['id']}").json()["persona"] == "coder"
    assert client.get(f"/api/chats/{chat['id']}/export?fmt=md").status_code == 200
    assert client.delete(f"/api/chats/{chat['id']}").json()["ok"]
    assert client.get("/api/chats/..%2F..%2Fsecrets").status_code == 404


def test_send_without_model_keeps_the_message(client, monkeypatch):
    chat = client.post("/api/chats", json={}).json()
    monkeypatch.setattr(llm, "endpoint", lambda cap="chat": (_ for _ in ()).throw(llm.Unavailable("llm.no_model")))
    with client.stream("POST", f"/api/chats/{chat['id']}/send", json={"content": "merhaba", "translate": False}) as r:
        body = "".join(r.iter_text())
    assert "error.llm.no_model" in body
    assert client.get(f"/api/chats/{chat['id']}").json()["messages"][0]["content"] == "merhaba"


def test_model_delete_cannot_escape(client):
    assert client.delete("/api/llm/models", params={"id": "../../data/settings.json"}).status_code == 404


def test_vault_lifecycle_over_http(client):
    from kanga import paths, vault

    paths.VAULT_FILE.unlink(missing_ok=True)
    vault.lock()
    assert client.post("/api/vault/setup", json={"password": "12345678"}).json()["enabled"]
    client.post("/api/vault/lock")
    assert client.post("/api/vault/unlock", json={"password": "nope-nope"}).status_code == 401
    assert client.post("/api/vault/unlock", json={"password": "12345678"}).json()["unlocked"]
    assert client.post("/api/vault/disable", json={"password": "12345678"}).json()["enabled"] is False


def test_hub_filters_auxiliary_files(monkeypatch):
    tree = [{"path": p, "size_bytes": s, "sha256": ""} for p, s in [
        ("mtp-model-BF16.gguf", 800_000_000), ("mmproj-F16.gguf", 900_000_000),
        ("model-Q4_K_M.gguf", 5_000_000_000), ("model-Q8_0.gguf", 9_000_000_000)]]
    monkeypatch.setattr(hub, "repo_tree", lambda repo: tree)
    monkeypatch.setattr(hub, "remote_meta", lambda repo, path: {})
    ranked = hub.rank_repo("x/y")
    names = [f["name"] for f in ranked["files"]]
    assert "mtp-model-BF16.gguf" not in names and "mmproj-F16.gguf" not in names
    assert [p["name"] for p in ranked["projectors"]] == ["mmproj-F16.gguf"]


def test_drive_info_and_clone_guard(tmp_path):
    info = usb.here()
    assert info["total"] > 0
    assert usb.clone(info["root"], [])["error"] == "usb.same_drive"


@pytest.fixture
def file_server(tmp_path):
    payload = b"kanga" * 300_000
    (tmp_path / "blob.bin").write_bytes(payload)
    handler = partial(SimpleHTTPRequestHandler, directory=str(tmp_path))
    handler.log_message = lambda *a, **k: None
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/blob.bin", payload
    server.shutdown()


def _wait(job_id, timeout=20):
    deadline = time.time() + timeout
    while time.time() < deadline:
        job = downloads.get(job_id)
        if job["status"] in {"done", "error", "cancelled"}:
            return job
        time.sleep(0.05)
    raise AssertionError("download did not finish")


def test_downloads_verify_checksums(file_server, tmp_path):
    url, payload = file_server
    good = downloads.start(url, tmp_path / "o" / "good.bin", kind="t", label="g",
                           sha256=hashlib.sha256(payload).hexdigest())
    assert _wait(good["id"])["status"] == "done"
    bad = downloads.start(url, tmp_path / "o" / "bad.bin", kind="t", label="b", sha256="0" * 64)
    job = _wait(bad["id"])
    assert job["status"] == "error" and "checksum" in job["error"]


def test_downloads_retry_on_network_errors(tmp_path, monkeypatch):
    monkeypatch.setattr(downloads, "RETRIES", 1)
    job = downloads.start("http://127.0.0.1:9/never.bin", tmp_path / "n.bin", kind="t", label="n")
    deadline = time.time() + 15
    seen_retry = False
    while time.time() < deadline:
        state = downloads.get(job["id"])
        seen_retry = seen_retry or "retrying" in (state.get("error") or "")
        if state["status"] == "error":
            break
        time.sleep(0.1)
    assert seen_retry and downloads.get(job["id"])["status"] == "error"


def test_streamed_answers_are_utf8_even_without_charset(monkeypatch):
    """Regression: SSE without charset must not be decoded as Latin-1."""
    from http.server import BaseHTTPRequestHandler

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            self.rfile.read(int(self.headers["Content-Length"]))
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            for piece in ["Karaköy'de ", "çay ", "içtik ☕"]:
                chunk = {"choices": [{"delta": {"content": piece}}]}
                self.wfile.write(f"data: {__import__('json').dumps(chunk, ensure_ascii=False)}\n\n".encode())
            self.wfile.write(b"data: [DONE]\n\n")

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(llm, "endpoint", lambda cap="chat": (f"http://127.0.0.1:{server.server_port}/v1", {}, "m"))
    text = "".join(c.get("delta", "") for c in llm.stream([{"role": "user", "content": "x"}]))
    server.shutdown()
    assert text == "Karaköy'de çay içtik ☕"


def test_agent_picks_tools_and_answers(client, monkeypatch):
    from kanga import agent

    replies = iter([
        {"content": "", "tool_calls": [{"id": "a", "function": {"name": "calculator", "arguments": '{"expression": "6*7"}'}}]},
        {"content": "The answer is 42."},
    ])
    seen = []

    def fake_chat_tools(messages, tools, **_):
        seen.append(messages[-1])
        return next(replies)

    monkeypatch.setattr(llm, "chat_tools", fake_chat_tools)
    chat = client.post("/api/chats", json={}).json()
    lines = client.post(f"/api/chats/{chat['id']}/send", json={"content": "6 times 7?", "translate": False,
                                                                "options": {"agent": True}}).text.splitlines()
    import json as _json

    events = [_json.loads(line) for line in lines]
    assert any(e["type"] == "agent_step" and e["step"]["tool"] == "calculator" for e in events)
    final = next(e for e in events if e["type"] == "final")["message"]
    assert final["content"] == "The answer is 42." and final["steps"][0]["ok"]
    assert seen[-1] == {"role": "tool", "tool_call_id": "a", "content": "42"}
    assert agent.execute("nope", {}).startswith("Unknown tool")
    assert agent.execute("calculator", {"expression": "__import__('os')"}).startswith("ValueError")


def test_browser_status_endpoint(client):
    data = client.get("/api/browser").json()
    assert set(data) == {"available", "open", "tabs"} and data["open"] is False


def test_agent_refuses_invented_urls(monkeypatch):
    from kanga import agent

    replies = iter([
        {"tool_calls": [{"id": "x", "function": {"name": "open_page", "arguments": '{"url": "https://made-up.example/x"}'}}]},
        {"content": "ok"},
    ])
    monkeypatch.setattr(llm, "chat_tools", lambda *a, **k: next(replies))
    events = list(agent.run([{"role": "user", "content": "hi"}]))
    assert events[1]["result"]["preview"].startswith("Refused") and events[-1]["steps"][0]["ok"] is False


def test_drafts_roundtrip_and_limits(client):
    assert client.get("/api/drafts/video").json() == {"draft": None}
    draft = {"opts": {"subject": "Kapadokya", "script": "x" * 1000}, "results": ["a"], "tab": "scenes"}
    assert client.put("/api/drafts/video", json={"draft": draft}).json() == {"ok": True}
    assert client.get("/api/drafts/video").json()["draft"] == draft
    assert client.put("/api/drafts/../keys", json={"draft": 1}).status_code in {400, 404}
    assert client.put("/api/drafts/unknown", json={"draft": 1}).status_code == 400
    assert client.put("/api/drafts/write", json={"draft": {"text": "y" * 500_000}}).status_code == 400
    assert client.put("/api/drafts/video", json={"draft": None}).json() == {"ok": True}
    assert client.get("/api/drafts/video").json() == {"draft": None}
