"""Offline voice with sherpa-onnx (Apache-2.0): text-to-speech (Piper/VITS,
Kokoro) and speech-to-text (Whisper). Models live in ``models/voice`` and
``models/stt``; the browser sends 16 kHz mono WAV so no ffmpeg is needed.
"""

from __future__ import annotations

import io
import json
import shutil
import tarfile
import threading
import wave
from pathlib import Path
from typing import Any

import numpy as np

from .. import downloads, paths

RELEASES = "https://github.com/k2-fsa/sherpa-onnx/releases/download"

VOICES = [
    {"id": "vits-piper-tr_TR-fahrettin-medium", "lang": "tr", "label": "Fahrettin (Türkçe, erkek)", "size_mb": 64},
    {"id": "vits-piper-tr_TR-fettah-medium", "lang": "tr", "label": "Fettah (Türkçe, erkek)", "size_mb": 64},
    {"id": "vits-piper-tr_TR-dfki-medium", "lang": "tr", "label": "DFKI (Türkçe, erkek)", "size_mb": 64},
    {"id": "vits-piper-en_US-lessac-high", "lang": "en", "label": "Lessac (English, female)", "size_mb": 110},
    {"id": "vits-piper-en_US-ryan-high", "lang": "en", "label": "Ryan (English, male)", "size_mb": 110},
    {"id": "kokoro-multi-lang-v1_1", "lang": "en", "label": "Kokoro (English/中文, 100+ voices)", "size_mb": 348},
    {"id": "vits-piper-en_GB-jenny_dioco-medium", "lang": "en", "label": "Jenny (English UK, female)", "size_mb": 64},
    {"id": "vits-piper-de_DE-thorsten-medium", "lang": "de", "label": "Thorsten (Deutsch, männlich)", "size_mb": 64},
    {"id": "vits-piper-fr_FR-siwis-medium", "lang": "fr", "label": "Siwis (Français, femme)", "size_mb": 64},
    {"id": "vits-piper-fr_FR-tom-medium", "lang": "fr", "label": "Tom (Français, homme)", "size_mb": 64},
    {"id": "vits-piper-es_ES-davefx-medium", "lang": "es", "label": "Davefx (Español, hombre)", "size_mb": 64},
    {"id": "vits-piper-es_MX-claude-high", "lang": "es", "label": "Claude (Español MX, mujer)", "size_mb": 110},
    {"id": "vits-piper-it_IT-paola-medium", "lang": "it", "label": "Paola (Italiano, donna)", "size_mb": 64},
    {"id": "vits-piper-it_IT-riccardo-x_low", "lang": "it", "label": "Riccardo (Italiano, uomo)", "size_mb": 28},
    {"id": "vits-piper-pt_BR-faber-medium", "lang": "pt", "label": "Faber (Português BR, masculino)", "size_mb": 64},
    {"id": "vits-piper-pt_PT-tugao-medium", "lang": "pt", "label": "Tugão (Português PT, masculino)", "size_mb": 64},
    {"id": "vits-piper-nl_NL-ronnie-medium", "lang": "nl", "label": "Ronnie (Nederlands, man)", "size_mb": 64},
    {"id": "vits-piper-nl_BE-nathalie-medium", "lang": "nl", "label": "Nathalie (Vlaams, vrouw)", "size_mb": 64},
    {"id": "vits-piper-pl_PL-darkman-medium", "lang": "pl", "label": "Darkman (Polski, mężczyzna)", "size_mb": 64},
    {"id": "vits-piper-pl_PL-zenski_wg_glos-medium", "lang": "pl", "label": "Żeński (Polski, kobieta)", "size_mb": 64},
    {"id": "vits-piper-cs_CZ-jirka-medium", "lang": "cs", "label": "Jirka (Čeština)", "size_mb": 64},
    {"id": "vits-piper-ro_RO-mihai-medium", "lang": "ro", "label": "Mihai (Română)", "size_mb": 64},
    {"id": "vits-piper-hu_HU-anna-medium", "lang": "hu", "label": "Anna (Magyar, nő)", "size_mb": 64},
    {"id": "vits-piper-el_GR-rapunzelina-low", "lang": "el", "label": "Rapunzelina (Ελληνικά)", "size_mb": 64},
    {"id": "vits-piper-sv_SE-lisa-medium", "lang": "sv", "label": "Lisa (Svenska, kvinna)", "size_mb": 64},
    {"id": "vits-piper-da_DK-talesyntese-medium", "lang": "da", "label": "Talesyntese (Dansk)", "size_mb": 64},
    {"id": "vits-piper-fi_FI-harri-medium", "lang": "fi", "label": "Harri (Suomi)", "size_mb": 64},
    {"id": "vits-piper-no_NO-talesyntese-medium", "lang": "nb", "label": "Talesyntese (Norsk)", "size_mb": 64},
    {"id": "vits-piper-ru_RU-irina-medium", "lang": "ru", "label": "Ирина (Русский, женский)", "size_mb": 64},
    {"id": "vits-piper-ru_RU-dmitri-medium", "lang": "ru", "label": "Дмитрий (Русский, мужской)", "size_mb": 64},
    {"id": "vits-piper-uk_UA-ukrainian_tts-medium", "lang": "uk", "label": "Українська", "size_mb": 64},
    {"id": "vits-piper-ar_JO-kareem-medium", "lang": "ar", "label": "كريم (العربية)", "size_mb": 64},
    {"id": "vits-piper-fa_IR-gyro-medium", "lang": "fa", "label": "Gyro (فارسی)", "size_mb": 64},
    {"id": "vits-piper-hi_IN-priyamvada-medium", "lang": "hi", "label": "प्रियंवदा (हिन्दी)", "size_mb": 64},
    {"id": "vits-piper-vi_VN-vais1000-medium", "lang": "vi", "label": "VAIS (Tiếng Việt)", "size_mb": 64},
    {"id": "vits-piper-id_ID-news_tts-medium", "lang": "id", "label": "News (Bahasa Indonesia)", "size_mb": 64},
    {"id": "vits-piper-zh_CN-huayan-medium", "lang": "zh", "label": "华妍 (中文)", "size_mb": 64},
]
STT_MODELS = [
    {"id": "sherpa-onnx-whisper-turbo", "label": "Whisper Turbo (99 languages, best)", "size_mb": 538},
    {"id": "sherpa-onnx-whisper-base", "label": "Whisper Base (fast)", "size_mb": 198},
    {"id": "sherpa-onnx-whisper-small", "label": "Whisper Small", "size_mb": 610},
]

_lock = threading.Lock()
_tts: dict[str, Any] = {}
_stt: dict[str, Any] = {}


# ---------------------------------------------------------------------------
# install
# ---------------------------------------------------------------------------

def _extract(job: dict[str, Any]) -> None:
    archive = Path(job["target"])
    dest = Path(job["meta"]["dest"])
    dest.mkdir(parents=True, exist_ok=True)
    # Unpack next to the target and move it in at the end, so an interrupted
    # install (drive pulled out, PC off) never leaves a half-written voice behind.
    staging = dest / f".unpacking-{archive.stem}"
    shutil.rmtree(staging, ignore_errors=True)
    with tarfile.open(archive, "r:bz2") as bundle:
        bundle.extractall(staging, filter="data")
    for folder in staging.iterdir():
        final = dest / folder.name
        shutil.rmtree(final, ignore_errors=True)
        folder.replace(final)
    shutil.rmtree(staging, ignore_errors=True)
    archive.unlink(missing_ok=True)


downloads.register_handler("voice-model", _extract)


def install(model_id: str) -> dict[str, Any]:
    if any(v["id"] == model_id for v in VOICES):
        url, dest, size = f"{RELEASES}/tts-models/{model_id}.tar.bz2", paths.VOICE_DIR, \
            next(v["size_mb"] for v in VOICES if v["id"] == model_id)
    elif any(m["id"] == model_id for m in STT_MODELS):
        url, dest, size = f"{RELEASES}/asr-models/{model_id}.tar.bz2", paths.STT_DIR, \
            next(m["size_mb"] for m in STT_MODELS if m["id"] == model_id)
    else:
        return {"ok": False, "error": "voice.unknown_model"}
    job = downloads.start(url, paths.DOWNLOADS_DIR / f"{model_id}.tar.bz2", kind="voice-model",
                          label=model_id, size=size * 1024 * 1024, meta={"dest": str(dest)})
    return {"ok": True, "job": job}


def installed() -> dict[str, list[str]]:
    def complete(folder: Path) -> bool:
        # an interrupted download or copy leaves the folder without its model file
        # (and a missing espeak file makes the speech library end the whole process, not raise)
        if (folder / "espeak-ng-data").is_dir() and not (folder / "espeak-ng-data" / "phontab").is_file():
            return False
        if folder.name.startswith("kokoro"):
            return (folder / "model.onnx").is_file() and (folder / "voices.bin").is_file()
        return any(p.stat().st_size > 1_000_000 for p in folder.glob("*.onnx"))

    def names(root: Path) -> list[str]:
        return sorted(p.name for p in root.iterdir()
                      if p.is_dir() and not p.name.startswith(".") and complete(p)) if root.is_dir() else []

    return {"voices": names(paths.VOICE_DIR), "stt": names(paths.STT_DIR)}


def default_voice(language: str = "") -> str:
    """The voice to use when none was chosen: one matching ``language`` if installed, else any."""
    voices = installed()["voices"]
    language = {"nb": "no", "zh-tw": "zh"}.get((language or "").lower(), (language or "").lower())
    for name in voices:
        if language and (f"-{language}_" in name.lower() or f"-{language}-" in name.lower()):
            return name
    return voices[0] if voices else ""


def catalog() -> dict[str, Any]:
    have = installed()
    return {
        "voices": [{**v, "installed": v["id"] in have["voices"]} for v in VOICES],
        "stt": [{**m, "installed": m["id"] in have["stt"]} for m in STT_MODELS],
    }


# ---------------------------------------------------------------------------
# text-to-speech
# ---------------------------------------------------------------------------

def _tts_engine(voice_id: str):
    import sherpa_onnx

    with _lock:
        if voice_id in _tts:
            return _tts[voice_id]
        root = paths.VOICE_DIR / voice_id
        if not root.is_dir():
            raise FileNotFoundError(voice_id)
        threads = 4
        if voice_id.startswith("kokoro"):
            model_cfg = sherpa_onnx.OfflineTtsModelConfig(
                kokoro=sherpa_onnx.OfflineTtsKokoroModelConfig(
                    model=str(root / "model.onnx"), voices=str(root / "voices.bin"),
                    tokens=str(root / "tokens.txt"), data_dir=str(root / "espeak-ng-data"),
                    lexicon=",".join(str(p) for p in sorted(root.glob("lexicon-*.txt"))),
                    dict_dir=str(root / "dict") if (root / "dict").is_dir() else ""),
                num_threads=threads)
        else:
            onnx = next((p for p in root.glob("*.onnx")), None)
            if onnx is None:
                raise FileNotFoundError(f"{voice_id}: no .onnx")
            model_cfg = sherpa_onnx.OfflineTtsModelConfig(
                vits=sherpa_onnx.OfflineTtsVitsModelConfig(
                    model=str(onnx), tokens=str(root / "tokens.txt"),
                    data_dir=str(root / "espeak-ng-data")),
                num_threads=threads)
        engine = sherpa_onnx.OfflineTts(sherpa_onnx.OfflineTtsConfig(model=model_cfg, max_num_sentences=2))
        _tts[voice_id] = engine
        return engine


def speakers(voice_id: str) -> int:
    try:
        return int(_tts_engine(voice_id).num_speakers)
    except Exception:  # noqa: BLE001
        return 1


def synthesize(text: str, voice_id: str, speed: float = 1.0, speaker: int = 0) -> bytes:
    engine = _tts_engine(voice_id)
    audio = engine.generate(text.strip(), sid=int(speaker), speed=float(speed))
    samples = np.asarray(audio.samples, dtype=np.float32)
    if not samples.size or not audio.sample_rate:
        raise RuntimeError("voice.no_audio")
    return wav_bytes(samples, int(audio.sample_rate))


def wav_bytes(samples: np.ndarray, rate: int) -> bytes:
    pcm = (np.clip(samples, -1.0, 1.0) * 32767).astype("<i2")
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(pcm.tobytes())
    return buffer.getvalue()


# ---------------------------------------------------------------------------
# speech-to-text
# ---------------------------------------------------------------------------

def _stt_engine(model_id: str, language: str):
    import sherpa_onnx

    key = f"{model_id}:{language}"
    with _lock:
        if key in _stt:
            return _stt[key]
        root = paths.STT_DIR / model_id
        encoder = next((p for p in sorted(root.glob("*encoder*.onnx")) if "int8" in p.name),
                       next(iter(sorted(root.glob("*encoder*.onnx"))), None))
        decoder = next((p for p in sorted(root.glob("*decoder*.onnx")) if "int8" in p.name),
                       next(iter(sorted(root.glob("*decoder*.onnx"))), None))
        tokens = next(iter(root.glob("*tokens.txt")), None)
        if not (encoder and decoder and tokens):
            raise FileNotFoundError(model_id)
        recognizer = sherpa_onnx.OfflineRecognizer.from_whisper(
            encoder=str(encoder), decoder=str(decoder), tokens=str(tokens),
            language=language or "", task="transcribe", num_threads=4)
        _stt[key] = recognizer
        return recognizer


def read_wav(data: bytes) -> tuple[np.ndarray, int]:
    with wave.open(io.BytesIO(data), "rb") as source:
        rate, channels, width = source.getframerate(), source.getnchannels(), source.getsampwidth()
        frames = source.readframes(source.getnframes())
    if width == 2:
        samples = np.frombuffer(frames, dtype="<i2").astype(np.float32) / 32768
    elif width == 4:
        samples = np.frombuffer(frames, dtype="<f4").astype(np.float32)
    else:
        raise ValueError("unsupported wav sample width")
    if channels > 1:
        samples = samples.reshape(-1, channels).mean(axis=1)
    return samples, rate


def transcribe(wav: bytes, model_id: str, language: str = "") -> dict[str, Any]:
    samples, rate = read_wav(wav)
    # Whisper tends to drop the last word when speech runs to the very end.
    samples = np.concatenate([samples, np.zeros(int(rate * 0.6), dtype=np.float32)])
    recognizer = _stt_engine(model_id, language)
    # Whisper works on 30 s windows; feed long audio in chunks.
    window = rate * 28
    parts = []
    for start in range(0, len(samples), window):
        stream = recognizer.create_stream()
        stream.accept_waveform(rate, samples[start:start + window])
        recognizer.decode_stream(stream)
        text = stream.result.text.strip()
        if text:
            parts.append(text)
    return {"text": " ".join(parts), "seconds": round(len(samples) / rate, 1),
            "language": json.loads(json.dumps(language or "auto"))}
