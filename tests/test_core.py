import io
import zipfile

import pytest

from kanga import documents, gguf, hardware, optimizer, paths, store, translate, vault
from tests.conftest import gguf_bytes, kv_bool_array, kv_u32, write_gguf

GB = 1024 ** 3


# --- GGUF -------------------------------------------------------------------

def test_metadata_basic_and_vocab():
    meta = gguf.normalise(gguf.read_raw(gguf_bytes("llama", layers=32, kv_heads=8)))
    assert meta["architecture"] == "llama"
    assert meta["layers"] == 32 and meta["kv_heads"] == 8 and meta["key_length"] == 128
    assert meta["kv_full_layers"] == 32 and meta["kv_swa_layers"] == 0
    assert meta["vocab"] == 10


def test_hybrid_model_only_counts_attention_layers():
    raw = gguf.read_raw(gguf_bytes("qwen35", layers=32, extra=[kv_u32("qwen35.full_attention_interval", 4)]))
    meta = gguf.normalise(raw)
    assert meta["kv_full_layers"] == 8 and meta["hybrid"]


def test_sliding_window_pattern_and_shared_kv():
    pattern = [True] * 5 + [False]
    raw = gguf.read_raw(gguf_bytes("gemma4", layers=42, extra=[
        kv_bool_array("gemma4.attention.sliding_window_pattern", pattern * 7),
        kv_u32("gemma4.attention.sliding_window", 512),
        kv_u32("gemma4.attention.shared_kv_layers", 18),
    ]))
    meta = gguf.normalise(raw)
    assert meta["kv_full_layers"] == 4  # 7 global layers x 24/42 that keep their own KV
    assert meta["kv_swa_layers"] == 20


@pytest.mark.parametrize("name", ["mmproj-F16.gguf", "mtp-gemma-4-12b-it-BF16.gguf", "model-draft.gguf"])
def test_auxiliary_files_are_never_chat_models(tmp_path, name):
    path = write_gguf(tmp_path / name, "llama")
    assert not gguf.is_chat_model(path)


def test_draft_architecture_is_not_a_chat_model(tmp_path):
    assert not gguf.is_chat_model(write_gguf(tmp_path / "helper.gguf", "gemma4-assistant"))
    assert gguf.is_chat_model(write_gguf(tmp_path / "model.gguf", "gemma4"))


# --- optimizer ----------------------------------------------------------------

def _hw(vram=8.0, ram=16.0):
    gpus = [hardware.GPU("RTX", "nvidia", vram)] if vram else []
    return hardware.Hardware(ram_total_gb=ram, ram_free_gb=4, gpus=gpus)


def _meta(**kw):
    base = {"architecture": "llama", "layers": 32, "kv_heads": 8, "key_length": 128, "value_length": 128,
            "context_length": 131072, "embedding": 4096, "kv_full_layers": 32, "vocab": 128000}
    return {**base, **kw}


def test_small_model_gets_lossless_cache_and_long_context():
    plan = optimizer.plan(_meta(), "smart", _hw(8.0), size_bytes=int(2.5 * GB))
    assert plan.device == "gpu" and plan.fits
    assert plan.ctx >= 32768


def test_bigger_model_trades_cache_precision_before_context():
    plan = optimizer.plan(_meta(), "smart", _hw(8.0), size_bytes=int(5.3 * GB))
    assert plan.device == "gpu"
    assert plan.cache_type in {"q8_0", "q4_0"} and plan.ctx >= 16384


def test_hybrid_models_fit_far_more_context():
    dense = optimizer.plan(_meta(), "context", _hw(8.0), size_bytes=int(5 * GB))
    hybrid = optimizer.plan(_meta(kv_full_layers=8), "context", _hw(8.0), size_bytes=int(5 * GB))
    assert hybrid.ctx > dense.ctx


def test_moe_larger_than_vram_keeps_experts_in_ram():
    plan = optimizer.plan(_meta(experts=32, experts_used=4), "smart", _hw(8.0, 32), size_bytes=int(12 * GB))
    assert plan.device == "moe_offload" and plan.fits and plan.ctx >= 16384


def test_too_big_is_reported():
    assert not optimizer.plan(_meta(), "smart", _hw(8.0, 8), size_bytes=int(40 * GB)).fits


def test_speed_profile_caps_context():
    assert optimizer.plan(_meta(), "speed", _hw(24.0), size_bytes=int(5 * GB)).ctx <= 16384


def test_server_args_leave_layer_count_to_fit():
    args = optimizer.server_args(optimizer.plan(_meta(), "smart", _hw(8.0), size_bytes=int(3 * GB)))
    assert "-ngl" not in args and "--cache-type-k" in args


# --- vault + store ------------------------------------------------------------

def test_vault_roundtrip_and_store_encryption():
    vault.lock()
    paths.VAULT_FILE.unlink(missing_ok=True)
    plain = paths.CHATS_DIR / "plain.json"
    plain.parent.mkdir(parents=True, exist_ok=True)
    plain.write_text('{"secret": "kanga"}', "utf-8")

    vault.setup("correct horse battery")
    assert store.encrypt_everything() >= 1
    enc = plain.with_name(plain.name + ".kenc")
    assert enc.exists() and not plain.exists()
    assert b"kanga" not in enc.read_bytes()
    assert store.read_json(plain)["secret"] == "kanga"

    vault.lock()
    with pytest.raises(vault.Locked):
        store.read_json(plain)
    with pytest.raises(vault.BadPassword):
        vault.unlock("wrong password!")
    vault.unlock("correct horse battery")
    assert store.read_json(plain)["secret"] == "kanga"

    vault.change_password("correct horse battery", "new password 123")
    vault.lock()
    vault.unlock("new password 123")
    assert store.decrypt_everything() >= 1
    paths.VAULT_FILE.unlink()
    vault.lock()
    assert plain.read_text("utf-8").startswith("{")


def test_vault_rejects_short_password():
    paths.VAULT_FILE.unlink(missing_ok=True)
    with pytest.raises(ValueError):
        vault.setup("short")


def test_gallery_items_and_ids():
    item = store.add_item("document", {"document.md": b"# hello"}, {"title": "Hello"})
    assert store.item_file(item["id"], "document.md") == b"# hello"
    assert any(i["id"] == item["id"] for i in store.list_items("document", "hello"))
    with pytest.raises(ValueError):
        store.item_dir("../../etc")
    store.delete_item(item["id"])


# --- translation helpers ------------------------------------------------------

def test_code_and_links_are_protected():
    text = "Kurulum için `pip install kanga` yaz:\n```python\nprint('merhaba')\n```\nhttps://example.com/a"
    body, kept = translate._protect(text)
    assert "pip install" not in body and "print(" not in body and "example.com" not in body
    assert translate._restore(body, kept) == text


def test_language_guess():
    assert translate.looks_like("Bu bir deneme cümlesidir, nasıl görünüyor?", "tr")
    assert translate.looks_like("This is a perfectly ordinary English sentence for testing.", "en")
    assert not translate.looks_like("Bu bir deneme cümlesidir, nasıl görünüyor?", "en")


# --- documents ------------------------------------------------------------------

def test_docx_and_text_extraction():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        z.writestr("word/document.xml", "<w:document><w:body><w:p><w:t>Merhaba</w:t></w:p><w:p><w:t>Dünya</w:t></w:p></w:body></w:document>")
    assert documents.extract("a.docx", buffer.getvalue()).split() == ["Merhaba", "Dünya"]
    assert documents.extract("notes.md", "çalışıyor".encode()) == "çalışıyor"
    with pytest.raises(ValueError):
        documents.extract("photo.exe", b"MZ")


def test_chunking_covers_everything():
    text = "\n".join(f"line {i}" for i in range(3000))
    chunks = documents.chunk(text, size=2000, overlap=100)
    assert chunks[0].startswith("line 0") and chunks[-1].endswith("line 2999")


def test_translate_blocks_keeps_code_in_place(monkeypatch):
    monkeypatch.setattr(translate, "translate", lambda text, target: f"[{target}]{text}")
    answer = "Intro paragraph.\n\n```py\nprint(1)\n```\n\nOutro paragraph."
    blocks = list(translate.translate_blocks(answer, "tr"))
    assert blocks[0] == "[tr]Intro paragraph."
    assert blocks[1] == "```py\nprint(1)\n```"
    assert blocks[2] == "[tr]Outro paragraph."


def test_live_stats_shape():
    data = hardware.live()
    assert data["ram_total_gb"] > 0 and "gpu" in data


def test_auto_model_prefers_what_runs_well_on_this_pc(monkeypatch):
    from kanga import settings
    from kanga.engines import llm

    big = write_gguf(paths.LLM_DIR / "big" / "big-Q4_K_M.gguf", "llama", pad=1)
    small = write_gguf(paths.LLM_DIR / "small" / "small-Q4_K_M.gguf", "llama", pad=1)
    sizes = {str(big): 30 * GB, str(small): 2 * GB}
    real = gguf.read_metadata
    monkeypatch.setattr(gguf, "read_metadata", lambda p: {**real(p), "size_bytes": sizes.get(str(p), 1)})
    monkeypatch.setattr(hardware, "snapshot", lambda: _hw(8.0, 16.0))
    monkeypatch.setattr(llm, "local_models", lambda: [{"id": "big/big-Q4_K_M.gguf"}, {"id": "small/small-Q4_K_M.gguf"}])
    settings.save({"llm_model": "big/big-Q4_K_M.gguf"})
    assert llm.default_model() == "small/small-Q4_K_M.gguf"  # 30 GB cannot run here
    settings.save({"llm_model": "small/small-Q4_K_M.gguf"})
    assert llm.default_model() == "small/small-Q4_K_M.gguf"
    settings.save({"llm_model": ""})


# ---------------------------------------------------------------------------
# video studio, context, providers
# ---------------------------------------------------------------------------

def test_video_options_are_clamped():
    from kanga import video

    opts = video.clean_options({"aspect": "4:3", "clip_max": 99, "count": 0, "color": "red", "transition": "x",
                                "music_volume": 7, "font": "Comic", "gallery_items": ["../etc", "20261127-101010-abcdef"],
                                "unknown": 1})
    assert opts["aspect"] == "9:16" and opts["clip_max"] == 10 and opts["count"] == 1
    assert opts["color"] == "#FFFFFF" and opts["transition"] == "none" and opts["music_volume"] == 1.0
    assert opts["font"] == "Poppins" and opts["gallery_items"] == ["20261127-101010-abcdef"] and "unknown" not in opts


def test_video_scenes_follow_sentences():
    from kanga import video

    scenes = video.split_sentences("Hello there, friend! This is the second sentence. Ok.\nA new line starts here? Yes")
    assert scenes == ["Hello there, friend!", "This is the second sentence. Ok.", "A new line starts here? Yes"]
    assert video._clean_script("**Title**\n# Heading\nNarrator: hi\nThe real text [music].") == "The real text ."


def test_video_subtitles_are_timed_and_styled(tmp_path):
    from kanga import video

    project = {"options": video.clean_options({"aspect": "16:9", "position": "top", "color": "#FF8800"}),
               "scenes": [{"text": "First line of the story.", "start": 0.0, "duration": 2.0},
                          {"text": "Second, a {braced} line.", "start": 2.0, "duration": 3.0}]}
    ass = video.write_subtitles(project, tmp_path).read_text("utf-8-sig")
    assert "PlayResX: 1920" in ass and "&H000088FF" in ass and ",8," in ass  # BGR colour, top alignment
    assert "Dialogue: 0,0:00:00.00," in ass and "(braced)" in ass and "{braced}" not in ass


def test_long_documents_keep_the_relevant_passage():
    from kanga import chat

    doc = "\n\n".join(f"Section {i}. " + "Filler words about nothing. " * 40 + (" The vault code is 4417." if i == 61 else "")
                      for i in range(120))
    out = chat.relevant_excerpts(doc, "What is the vault code?", 9000)
    assert "4417" in out and len(out) < 9500 and out.startswith("[Long document")
    assert chat.relevant_excerpts("short", "q", 100) == "short"


def test_smart_profile_uses_the_full_trained_context():
    from kanga import hardware, optimizer

    hw = hardware.Hardware(ram_total_gb=16, ram_free_gb=10, cpu="x", cpu_threads=16, platform="win",
                           gpus=[hardware.GPU(name="GPU", vendor="nvidia", vram_gb=8, free_vram_gb=7.5)])
    gemma = {"layers": 42, "kv_heads": 2, "key_length": 256, "value_length": 256, "context_length": 131072,
             "kv_full_layers": 7, "kv_swa_layers": 35, "sliding_window": 512, "embedding": 2560, "vocab": 262144,
             "size_bytes": int(5.0 * 1024 ** 3)}
    smart = optimizer.plan(gemma, "smart", hw)
    assert smart.ctx >= 98304 and smart.cache_type in {"f16", "q8_0"}  # far above the old 64K cap, with headroom
    extended = optimizer.plan(gemma, "context", hw, extend=True)
    assert extended.ctx > 131072 and extended.rope_scale > 1
    args = optimizer.server_args(extended)
    assert "--rope-scaling" in args and "--cache-reuse" in args
    assert optimizer.plan(gemma, "context", hw, extend=False).rope_scale == 1.0


def test_agent_questions_become_a_form():
    from kanga import agent

    assert agent._asks_questions("Sure!\n- What topic?\n- Which language?\n- How long?")
    assert not agent._asks_questions("Here is your answer. Is that ok?")
    form = agent._form({"intro": "x", "questions": [{"question": "Topic?", "options": ["a", "b"]}, {"bad": 1}]})
    assert form["questions"] == [{"id": "q1", "question": "Topic?", "options": ["a", "b"]}]


def test_agent_repairs_small_model_tool_calls():
    from kanga import agent

    assert agent.repair_call("web_search", '{"query": "x"}') == ("research", {"question": "x"}, "")
    assert agent.repair_call("open_page", "https://example.com")[:2] == ("read_url", {"url": "https://example.com"})
    assert agent.repair_call("browser", '{"arguments": {"action": "back"}}')[:2] == ("browser", {"action": "back"})
    name, args, problem = agent.repair_call("research", "{}")
    assert problem.startswith("Missing question")
    assert agent._wants_details("Bana bir video yap.", "Konusu ne olsun?")
    assert not agent._wants_details("Merhaba", "Size nasıl yardımcı olabilirim?")


def test_page_reader_extracts_main_text():
    from kanga import webread

    parser = webread._Extractor("https://example.com/a")
    parser.feed("<html><head><title>T</title><script>var x=1</script></head><body><nav>menu</nav>"
                "<article><h1>Head</h1><p>First paragraph with words.</p><a href='/b'>Link B</a></article></body></html>")
    text = webread._clean("".join(parser.main_parts))
    assert "First paragraph" in text and "var x" not in text and "menu" not in text
    assert parser.links == [("Link B", "https://example.com/b")] and parser.title == "T"
    assert "Selanik" in webread.best_passages("Intro text that is long enough to count here.\n\n"
                                               "Atatürk 1881'de Selanik'te doğdu ve büyüdü burada.", "Atatürk nerede doğdu", 60)


class _Reply:
    def __init__(self, payload=None, content=b""):
        self.status_code, self._payload, self.content = 200, payload, content

    def json(self):
        return self._payload


def _cloud_voice(monkeypatch, provider, model="", voice=""):
    from kanga import cloud, providers

    entry = {"mode": "api", "provider": provider, "model": model, "url": "", "voice": voice}
    monkeypatch.setattr(cloud, "engine", lambda cap: entry)
    monkeypatch.setattr(cloud.keys, "get", lambda name: "k-123")
    sent = []

    def post(url, **kw):
        sent.append((url, kw))
        return _Reply(*providers_reply[0])

    providers_reply = [((), b"")]
    monkeypatch.setattr(providers.requests, "post", post)
    return providers, sent, providers_reply


def test_gemini_voice_and_transcription(monkeypatch):
    import base64

    providers, sent, reply = _cloud_voice(monkeypatch, "gemini", voice="Puck")
    reply[0] = ({"candidates": [{"content": {"parts": [{"inlineData": {"data": base64.b64encode(b"\0\0" * 240).decode()}}]}}]},)
    wav = providers.tts("Merhaba", cap="tts")
    assert wav[:4] == b"RIFF"
    url, kw = sent[-1]
    assert url.endswith("/models/gemini-2.5-flash-preview-tts:generateContent")
    assert kw["headers"]["x-goog-api-key"] == "k-123" and "Authorization" not in kw["headers"]
    assert kw["json"]["generationConfig"]["speechConfig"]["voiceConfig"]["prebuiltVoiceConfig"]["voiceName"] == "Puck"
    reply[0] = ({"candidates": [{"content": {"parts": [{"text": " Merhaba dünya "}]}}]},)
    assert providers.stt(wav, "tr", cap="stt")["text"] == "Merhaba dünya"
    assert sent[-1][0].endswith("/models/gemini-2.5-flash:generateContent")


def test_deepgram_and_elevenlabs_speech(monkeypatch):
    providers, sent, reply = _cloud_voice(monkeypatch, "deepgram")
    reply[0] = ({"results": {"channels": [{"alternatives": [{"transcript": "hello"}], "detected_language": "en"}]}},)
    assert providers.stt(b"RIFF", cap="stt") == {"text": "hello", "language": "en", "seconds": 0}
    assert sent[-1][1]["headers"]["Authorization"] == "Token k-123"
    reply[0] = (None, b"RIFFwav")
    assert providers.tts("hi", cap="tts") == b"RIFFwav"
    assert sent[-1][1]["params"]["model"] == "aura-2-thalia-en"
    providers, sent, reply = _cloud_voice(monkeypatch, "elevenlabs")
    reply[0] = ({"text": "selam", "language_code": "tr"},)
    assert providers.stt(b"RIFF", cap="stt")["text"] == "selam"
    assert sent[-1][0].endswith("/speech-to-text")


def test_split_model_parts_and_completeness(tmp_path):
    first = tmp_path / "big-00001-of-00003.gguf"
    first.write_bytes(b"x" * 10)
    (tmp_path / "big-00002-of-00003.gguf").write_bytes(b"y" * 20)
    assert [p.name for p in gguf.split_parts(first)] == [f"big-0000{i}-of-00003.gguf" for i in (1, 2, 3)]
    assert not gguf.complete(first) and gguf.total_size(first) == 30
    (tmp_path / "big-00003-of-00003.gguf").write_bytes(b"z" * 5)
    assert gguf.complete(first) and gguf.total_size(first) == 35
    single = tmp_path / "small.gguf"
    single.write_bytes(b"s")
    assert gguf.split_parts(single) == [single] and gguf.complete(single)


def test_failed_regenerate_keeps_the_previous_answer(monkeypatch):
    from kanga import chat

    saved = []
    monkeypatch.setattr(chat.store, "save_chat", lambda c: saved.append(c))
    chat._save_after_error({"messages": []}, regenerate=True)
    assert saved == []
    chat._save_after_error({"messages": [1]}, regenerate=False)
    assert saved == [{"messages": [1]}]


def test_pause_stays_paused_and_cancel_marks_discard(monkeypatch, tmp_path):
    import threading

    from kanga import downloads

    monkeypatch.setattr(downloads, "_persist", lambda: None)
    for job_id in ("p1", "c1"):
        downloads._jobs[job_id] = {"id": job_id, "status": "running", "target": str(tmp_path / f"{job_id}.bin")}
        downloads._cancel[job_id] = threading.Event()
    assert downloads.pause("p1") and downloads._jobs["p1"]["status"] == "paused"
    assert downloads._cancel["p1"].is_set() and "p1" not in downloads._discard
    assert downloads.cancel("c1") and downloads._jobs["c1"]["status"] == "cancelled" and "c1" in downloads._discard
    for job_id in ("p1", "c1"):
        downloads._jobs.pop(job_id)
        downloads._cancel.pop(job_id)
    downloads._discard.discard("c1")


def test_ask_user_accepts_plain_text_questions():
    from kanga import agent

    form = agent._form({"intro": "", "questions": ["Which city?", {"question": "How long?", "options": ["1 day"]}]})
    assert [q["question"] for q in form["questions"]] == ["Which city?", "How long?"]
    assert len(agent._form({"questions": "Which city? How long?"})["questions"]) == 2
