import { Check, Download, FileAudio, Loader2, Mic, Play, Save, Square } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api";
import { fileToWav, Recorder } from "../audio";
import { EnginePicker } from "../components/engines";
import { Callout, DownloadsPanel, Field } from "../components/ui";
import { BRIDGE_LANGUAGES, languageName } from "../i18n";
import { useDraft } from "../components/draft";
import { useStore } from "../store";

interface VoiceEntry { id: string; lang?: string; label: string; size_mb: number; installed: boolean }

export default function VoicePage() {
  const { t, fail, toast, prefs, save, lang } = useStore();
  const ttsLocal = prefs?.engines?.tts.mode !== "api";
  const sttLocal = prefs?.engines?.stt.mode !== "api";
  const [tab, setTab] = useState<"speak" | "listen" | "voices">("speak");
  const [catalog, setCatalog] = useState<{ voices: VoiceEntry[]; stt: VoiceEntry[] }>({ voices: [], stt: [] });
  const [text, setText] = useState("");
  const [speed, setSpeed] = useState(1);
  const [speaker, setSpeaker] = useState(0);
  const [translateTo, setTranslateTo] = useState("");
  const [audioUrl, setAudioUrl] = useState("");
  const [busy, setBusy] = useState("");
  const [transcript, setTranscript] = useState<{ text: string; translated?: string; seconds?: number } | null>(null);
  const [sttLang, setSttLang] = useState(prefs?.user_language || "");
  const [sttTranslate, setSttTranslate] = useState("");
  const [recording, setRecording] = useState(false);
  useDraft("voice", { tab, text, speed, speaker, translateTo, sttLang, sttTranslate }, (d) => {
    if (d.tab) setTab(d.tab);
    if (typeof d.text === "string") setText(d.text);
    if (typeof d.speed === "number") setSpeed(d.speed);
    if (typeof d.speaker === "number") setSpeaker(d.speaker);
    if (typeof d.translateTo === "string") setTranslateTo(d.translateTo);
    if (typeof d.sttLang === "string") setSttLang(d.sttLang);
    if (typeof d.sttTranslate === "string") setSttTranslate(d.sttTranslate);
  });
  const [level, setLevel] = useState(0);
  const recorder = useRef<Recorder | null>(null);
  const fileInput = useRef<HTMLInputElement | null>(null);

  // polled in the background (the page stays alive): a hiccup must not toast on other pages
  const load = useCallback(() => api.get<typeof catalog>("/api/voice/catalog").then(setCatalog).catch(() => {}), []);
  useEffect(() => { load(); const id = setInterval(load, 6000); return () => clearInterval(id); }, [load]);

  const voices = catalog.voices.filter((v) => v.installed);
  const voice = prefs?.tts_voice && voices.some((v) => v.id === prefs.tts_voice) ? prefs.tts_voice : voices[0]?.id || "";
  const sttModels = catalog.stt.filter((m) => m.installed);

  const speak = async (store = false) => {
    if (!text.trim() || !voice) return;
    setBusy(store ? "save" : "speak");
    try {
      const blob = await api.blob("/api/voice/tts", { text, voice: ttsLocal ? voice : "", speed, speaker, translate_to: translateTo || undefined, save: store });
      const url = URL.createObjectURL(blob);
      setAudioUrl(url);
      if (!store) new Audio(url).play();
      else toast(t("voice.saved"));
    } catch (e) { fail(e); } finally { setBusy(""); }
  };

  const transcribe = async (wav: Blob, persist = true) => {
    setBusy("stt");
    try {
      const q = new URLSearchParams({ lang: sttLang, translate_to: sttTranslate, save: String(persist) });
      setTranscript(await api.raw(`/api/voice/stt?${q}`, wav));
    } catch (e) { fail(e); } finally { setBusy(""); }
  };

  const toggleRecord = async () => {
    if (recording && recorder.current) {
      setRecording(false);
      transcribe(await recorder.current.stop());
      return;
    }
    try { recorder.current = new Recorder(); await recorder.current.start(setLevel); setRecording(true); }
    catch { toast(t("voice.mic_denied"), "error"); }
  };

  return (
    <div className="page-inner">
      <div className="head">
        <div><h1>{t("voice.title")}</h1><p>{t("voice.subtitle")}</p></div>
        <div className="tabs">
          {(["speak", "listen", "voices"] as const).map((x) => <button key={x} className={`tab ${tab === x ? "on" : ""}`} onClick={() => setTab(x)}>{t(`voice.tab.${x}`)}</button>)}
        </div>
      </div>

      {tab === "speak" && (
        <div className="split">
          <section className="card stack">
            <textarea className="textarea" rows={12} placeholder={t("voice.tts_placeholder")} value={text} onChange={(e) => setText(e.target.value)} />
            <span className="faint">{t("voice.chars", { n: text.length })}</span>
          </section>
          <aside className="card stack">
            <EnginePicker cap="tts" compact>
              {!voices.length ? <Callout kind="accent"><div className="stack" style={{ gap: 8 }}>{t("voice.no_voices")}<button className="btn sm primary" onClick={() => setTab("voices")}>{t("voice.get_voices")}</button></div></Callout> : (
                <select className="select" value={voice} onChange={(e) => save({ tts_voice: e.target.value })}>
                  {voices.map((v) => <option key={v.id} value={v.id}>{v.label}</option>)}
                </select>
              )}
            </EnginePicker>
            {ttsLocal && voice.startsWith("kokoro") && <Field label={`${t("voice.speaker")} · ${speaker}`}><input type="range" min={0} max={102} value={speaker} onChange={(e) => setSpeaker(Number(e.target.value))} /></Field>}
            <Field label={`${t("voice.speed")} · ${speed.toFixed(2)}×`}><input type="range" min={0.6} max={1.6} step={0.05} value={speed} onChange={(e) => setSpeed(Number(e.target.value))} /></Field>
            <Field label={t("voice.translate_first")}>
              <select className="select" value={translateTo} onChange={(e) => setTranslateTo(e.target.value)}>
                <option value="">{t("voice.no_translation")}</option>
                {BRIDGE_LANGUAGES.map((c) => <option key={c} value={c}>{languageName(c, lang)}</option>)}
              </select>
            </Field>
            <div className="row">
              <button className="btn primary" disabled={!!busy || !text.trim() || (ttsLocal && !voices.length)} onClick={() => speak(false)}>{busy === "speak" ? <Loader2 size={15} className="spin" /> : <Play size={15} />}{t("voice.speak")}</button>
              <button className="btn" disabled={!!busy || !text.trim() || (ttsLocal && !voices.length)} onClick={() => speak(true)}><Save size={15} />{t("voice.save")}</button>
            </div>
            {audioUrl && <><audio src={audioUrl} controls style={{ width: "100%" }} /><a className="btn sm" href={audioUrl} download="kanga-speech.wav"><Download size={14} />WAV</a></>}
          </aside>
        </div>
      )}

      {tab === "listen" && (
        <div className="split">
          <section className="card stack">
            {sttLocal && !sttModels.length && <Callout kind="accent"><div className="stack" style={{ gap: 8 }}>{t("voice.no_stt")}<button className="btn sm primary" onClick={() => setTab("voices")}>{t("voice.get_voices")}</button></div></Callout>}
            <div className="row" style={{ justifyContent: "center", padding: "24px 0" }}>
              <button className={`btn lg ${recording ? "primary" : ""}`} disabled={(sttLocal && !sttModels.length) || busy === "stt"} onClick={toggleRecord}
                style={recording ? { boxShadow: `0 0 0 ${3 + level * 16}px rgba(139,124,255,.3)` } : undefined}>
                {recording ? <Square size={18} /> : <Mic size={18} />}{recording ? t("voice.stop_record") : t("voice.record")}
              </button>
              <button className="btn lg" disabled={(sttLocal && !sttModels.length) || busy === "stt"} onClick={() => fileInput.current?.click()}><FileAudio size={18} />{t("voice.from_file")}</button>
              <input ref={fileInput} type="file" accept="audio/*,video/*" hidden onChange={async (e) => {
                const f = e.target.files?.[0]; e.target.value = "";
                if (!f) return;
                setBusy("stt");
                try { await transcribe(await fileToWav(f)); } catch { toast(t("voice.bad_file"), "error"); setBusy(""); }
              }} />
            </div>
            {busy === "stt" && <div className="thinking" style={{ justifyContent: "center" }}><Loader2 size={15} className="spin" />{t("voice.transcribing")}</div>}
            {transcript && (
              <div className="stack">
                <div className="row between"><b>{t("voice.transcript")}</b><span className="faint">{transcript.seconds}s</span></div>
                <textarea className="textarea" rows={8} value={transcript.text} readOnly />
                {transcript.translated && <><b>{t("voice.translation")}</b><textarea className="textarea" rows={6} value={transcript.translated} readOnly /></>}
                <div className="row">
                  <button className="btn sm" onClick={() => navigator.clipboard.writeText(transcript.translated || transcript.text).then(() => toast(t("common.copied")))}><Check size={14} />{t("common.copy")}</button>
                </div>
              </div>
            )}
          </section>
          <aside className="card stack">
            <EnginePicker cap="stt" compact>
              <select className="select" value={prefs?.stt_model || sttModels[0]?.id || ""} onChange={(e) => save({ stt_model: e.target.value })}>
                {sttModels.map((m) => <option key={m.id} value={m.id}>{m.label}</option>)}
              </select>
            </EnginePicker>
            <Field label={t("voice.spoken_language")}>
              <select className="select" value={sttLang} onChange={(e) => setSttLang(e.target.value)}>
                <option value="">{t("common.auto")}</option>
                {BRIDGE_LANGUAGES.map((c) => <option key={c} value={c}>{languageName(c, lang)}</option>)}
              </select>
            </Field>
            <Field label={t("voice.translate_result")}>
              <select className="select" value={sttTranslate} onChange={(e) => setSttTranslate(e.target.value)}>
                <option value="">{t("voice.no_translation")}</option>
                {BRIDGE_LANGUAGES.map((c) => <option key={c} value={c}>{languageName(c, lang)}</option>)}
              </select>
            </Field>
            <span className="faint">{t("voice.stt_hint")}</span>
          </aside>
        </div>
      )}

      {tab === "voices" && (
        <div className="split">
          <div>
            {(["voices", "stt"] as const).map((group) => (
              <section key={group} className="card">
                <h3 className="card-title">{t(`voice.group.${group}`)}</h3>
                <div className="list">
                  {catalog[group].map((v) => (
                    <div key={v.id} className="list-item">
                      <div className="grow"><b>{v.label}</b><div className="faint">{v.size_mb} MB{v.lang ? ` · ${languageName(v.lang, lang)}` : ""}</div></div>
                      {v.installed ? <span className="tag ok"><Check size={12} />{t("common.installed")}</span> :
                        <button className="btn sm" onClick={() => api.post("/api/voice/install", { id: v.id }).then(() => { toast(t("models.download_started")); load(); }).catch(fail)}><Download size={14} />{t("common.install")}</button>}
                    </div>
                  ))}
                </div>
              </section>
            ))}
          </div>
          <aside><DownloadsPanel kinds={["voice-model"]} /></aside>
        </div>
      )}
    </div>
  );
}
