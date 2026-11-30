import io
import wave

import numpy as np

from kanga import documentary as doc
from kanga import providers


def _wav(parts: list[tuple[float, bool]], rate: int = 24000) -> bytes:
    """Speech-like audio: (seconds, loud?) pieces."""
    chunks = []
    for seconds, loud in parts:
        n = int(rate * seconds)
        t = np.arange(n) / rate
        chunks.append((np.sin(2 * np.pi * 220 * t) * (8000 if loud else 0)).astype(np.int16))
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(np.concatenate(chunks).tobytes())
    return buffer.getvalue()


def test_pauses_and_split_timing_follow_the_speech():
    data = _wav([(2.0, True), (0.4, False), (5.0, True), (0.4, False), (1.0, True)])
    with wave.open(io.BytesIO(data)) as w:
        frames = w.readframes(w.getnframes())
    gaps = doc.pauses(frames, 24000, 1, 2)
    assert len(gaps) == 2 and abs(gaps[0] - 2.2) < 0.1 and abs(gaps[1] - 7.6) < 0.1
    # characters alone would put the first boundary at 2.95 s; the pause moves it to 2.2 s
    durations = doc.split_timing(["a" * 30, "b" * 50, "c" * 20], 8.8, gaps)
    assert abs(durations[0] - 2.2) < 0.1 and abs(sum(durations) - 8.8) < 0.01


def test_group_scenes_starts_a_new_request_at_each_chapter():
    scenes = [{"text": "x" * 400, "chapter": "One"}, {"text": "x" * 400}, {"text": "x" * 400},
              {"text": "x" * 100, "chapter": "Two"}, {"text": "x" * 100}]
    groups = doc.group_scenes(scenes, 1000)
    assert [len(g) for g in groups] == [2, 1, 2]


def test_speak_batched_uses_few_requests_and_waits_out_rate_limits(monkeypatch, tmp_path):
    from kanga import cloud

    monkeypatch.setattr(cloud, "engine", lambda cap: {"mode": "api", "provider": "gemini", "model": "",
                                                       "url": "", "voice": "Kore"})
    calls = []

    def fake_tts(text, voice_id="", speed=1.0, speaker=0, language="", cap="tts", style=""):
        calls.append((text, style))
        if len(calls) == 1:
            raise providers.ProviderError("provider.http_429: quota, retry in 0.01s")
        return _wav([(1.5, True), (0.4, False), (1.5, True)])

    monkeypatch.setattr(providers, "tts", fake_tts)
    monkeypatch.setattr(doc.time, "sleep", lambda s: None)
    scenes = [{"text": "First sentence here.", "chapter": "Intro"}, {"text": "Second sentence here."}]
    out, total = doc.speak_batched(scenes, {"voice_rate": 1.0, "language": "en", "style": "documentary"}, tmp_path)
    assert len(calls) == 2 and "documentary" in calls[-1][1]  # one retry, then one request for both sentences
    assert out.is_file() and abs(total - (3.4 + 0.45)) < 0.05
    assert scenes[1]["start"] > 1.4 and abs(scenes[0]["duration"] - 1.7) < 0.15


def test_commons_licences():
    for ok in ("CC BY-SA 4.0", "CC BY 2.0", "CC0", "Public domain", "PD-old"):
        assert doc.LICENCE_OK.search(ok) and not doc.LICENCE_BAD.search(ok), ok
    for bad in ("CC BY-NC 2.0", "CC BY-NC-SA 3.0", "CC BY-ND 4.0", "Fair use"):
        assert not (doc.LICENCE_OK.search(bad) and not doc.LICENCE_BAD.search(bad)), bad


def test_youtube_chapters_srt_and_description():
    scenes = [{"text": "Hello.", "start": 0.2, "duration": 3, "chapter": "Intro"},
              {"text": "More.", "start": 3.2, "duration": 20},
              {"text": "Middle.", "start": 23.2, "duration": 40, "chapter": "The rise"},
              {"text": "Tiny.", "start": 63.2, "duration": 5, "chapter": "Too close"},
              {"text": "End.", "start": 68.2, "duration": 30, "chapter": "Legacy"}]
    marks = doc.chapters(scenes)
    assert marks[0] == (0.0, "Intro") and [m[1] for m in marks] == ["Intro", "The rise", "Legacy"]
    assert "00:00:03,200 --> 00:00:22,900" in doc.srt(scenes)
    text = doc.description({"title": "T", "description": "D", "tags": ["a b", "c"]}, marks, ["Ann - CC BY 4.0"])
    assert "0:23 The rise" in text and "1:08 Legacy" in text and "- Ann - CC BY 4.0" in text and "#ab" in text
