import { ArrowLeft, ArrowRight, Check, Cpu, Download, Globe2, Image as ImageIcon, Lock, Mic, PartyPopper, Volume2 } from "lucide-react";
import { useEffect, useState } from "react";
import { api } from "../api";
import type { Plan } from "../api";
import { EnginePicker } from "../components/engines";
import { Callout, DownloadRow, Field } from "../components/ui";
import { UI_LANGUAGES } from "../i18n";
import { useStore } from "../store";
import { PlanBadges } from "./Models";

interface Rec { id: string; repo: string; title: string; est_size_gb: number; recommended: boolean; plan: Plan; vision: boolean; tags: string[] }
interface Voice { id: string; lang: string; label: string; size_mb: number; installed: boolean }

const STEPS = 4;

/** First run: language, the AI for this computer (local first, cloud right below), optional encryption. */
export default function Welcome() {
  const { t, system, save, fail, refresh, go, lang, prefs, live } = useStore();
  const [step, setStep] = useState(0);
  const [pw, setPw] = useState({ a: "", b: "" });
  const [recs, setRecs] = useState<Rec[]>([]);
  const [brain, setBrain] = useState("");
  const [voices, setVoices] = useState<Voice[]>([]);
  const [extras, setExtras] = useState({ voice: true, stt: true, image: false });
  const [busy, setBusy] = useState(false);
  const [installed, setInstalled] = useState<string[]>([]);
  const [sttReady, setSttReady] = useState(false);
  const onDrive = (r: Rec) => installed.includes((r.repo || "").replace("/", "__"));
  const hw = system?.hardware;

  useEffect(() => {
    if (step !== 1) return;
    const load = () => Promise.all([api.get<{ items: Rec[] }>("/api/hub/recommend"),
      api.get<{ items: { id: string }[] }>("/api/llm/models").catch(() => ({ items: [] }))]).then(([r, have]) => {
      const repos = have.items.map((m) => m.id.split("/")[0]);
      setInstalled(repos);
      setRecs(r.items);
      // a model already on the drive is the default: nothing to download
      const onDrive = r.items.find((x) => x.plan.fits && repos.includes(x.repo.replace("/", "__")));
      setBrain((b) => b || onDrive?.id || r.items.find((x) => x.recommended)?.id || "");
    }).catch(() => {});
    load();
    const timer = setTimeout(load, 6000); // real architectures arrive in the background
    api.get<{ voices: Voice[]; stt: Voice[] }>("/api/voice/catalog").then((r) => {
      setVoices(r.voices);
      setSttReady((r.stt || []).some((m) => m.installed));
    }).catch(() => {});
    return () => clearTimeout(timer);
  }, [step]);

  const pickLanguage = (code: string) => save({ ui_language: code, user_language: code.split("-")[0] }).catch(fail);
  const local = prefs?.engines?.chat.mode === "local";
  const top = recs.filter((r) => r.plan.fits && !r.tags.includes("translation"))
    .sort((a, b) => Number(onDrive(b)) - Number(onDrive(a))).slice(0, 5);  // models on the drive first
  const userLang = (prefs?.user_language || lang).split("-")[0];
  const voice = voices.find((v) => v.lang === userLang) || voices.find((v) => v.lang === "en");
  const jobs = live.downloads.filter((d) => ["queued", "running", "verifying", "paused", "error"].includes(d.status));

  const install = async () => {
    setBusy(true);
    try {
      const chosen = recs.find((r) => r.id === brain);
      if (local && brain && !(chosen && onDrive(chosen))) await api.post("/api/hub/install", { id: brain });
      if (extras.voice && voice && !voice.installed) await api.post("/api/voice/install", { id: voice.id });
      if (extras.stt && !sttReady) await api.post("/api/voice/install", { id: "sherpa-onnx-whisper-turbo" });
      if (extras.image) await api.post("/api/hub/image-install", { id: "z-image-turbo" });
      setStep(2);
    } catch (e) { fail(e); } finally { setBusy(false); }
  };

  const finish = async (toModels: boolean) => {
    if (pw.a) {
      if (pw.a !== pw.b || pw.a.length < 8) return fail(new Error(t("vault.mismatch")));
      try { await api.post("/api/vault/setup", { password: pw.a }); } catch (e) { return fail(e); }
    }
    await save({ onboarded: true, translate_chat: local && !lang.startsWith("en") });
    await refresh();
    if (toModels) go("models");
  };

  return (
    <div className="backdrop">
      <div className="modal" style={{ width: "min(820px, 100%)" }}>
        <div className="row" style={{ gap: 6, padding: "20px 26px 0" }}>
          {Array.from({ length: STEPS }, (_, i) => <span key={i} style={{ flex: 1, height: 4, borderRadius: 4, background: i <= step ? "var(--grad)" : "var(--line)" }} />)}
        </div>

        {step === 0 && (
          <>
            <div className="modal-head"><img className="hero-mark" src="/icon.svg" alt="" /><h2 style={{ marginTop: 12 }}>{t("welcome.title")}</h2><p className="muted">{t("welcome.text")}</p></div>
            <div className="modal-body stack">
              <Field label={<span className="row nowrap" style={{ gap: 6 }}><Globe2 size={15} />{t("settings.ui_language")}</span>}>
                <select className="select" value={lang} onChange={(e) => pickLanguage(e.target.value)} autoFocus>
                  {UI_LANGUAGES.map((l) => <option key={l.code} value={l.code}>{l.native}{l.native !== l.english ? ` — ${l.english}` : ""}</option>)}
                </select>
              </Field>
              <div className="grid-3">
                <div className="stat"><span className="faint">{t("welcome.gpu")}</span><b>{hw?.best_gpu?.name?.replace(/NVIDIA GeForce |AMD Radeon /, "") || (system?.probed ? t("models.cpu_only") : "…")}</b><span className="faint">{hw?.best_gpu ? `${hw.best_gpu.vram_gb} GB VRAM` : ""}</span></div>
                <div className="stat"><span className="faint">{t("welcome.ram")}</span><b>{hw?.ram_total_gb ?? "…"} GB</b></div>
                <div className="stat"><span className="faint">{t("welcome.drive")}</span><b>{system?.drive.label || system?.drive.root || "…"}</b><span className="faint">{system?.drive.filesystem} · {t(`drive.type.${system?.drive.type || "fixed"}`)}</span></div>
              </div>
              {system?.drive.fat32_warning && <Callout kind="warn">{t("drive.fat32")}</Callout>}
              <Callout kind="accent">{t("welcome.privacy")}</Callout>
            </div>
            <div className="modal-foot"><button className="btn ghost" onClick={() => save({ onboarded: true })}>{t("welcome.skip")}</button><button className="btn primary" onClick={() => setStep(1)}>{t("welcome.start")}<ArrowRight size={16} /></button></div>
          </>
        )}

        {step === 1 && (
          <>
            <div className="modal-head"><h2>{t("welcome.brain")}</h2><p className="muted">{t("welcome.brain_text")}</p></div>
            <div className="modal-body stack" style={{ maxHeight: "62vh", overflow: "auto" }}>
              <EnginePicker cap="chat" localLabel={t("welcome.local_title")} localHint={t("welcome.local_hint")}>
                <div className="stack" style={{ gap: 8 }}>
                  {!top.length && <span className="faint">{t("welcome.loading_recs")}</span>}
                  {top.map((r) => (
                    <button key={r.id} className={`option ${brain === r.id ? "on" : ""}`} onClick={() => setBrain(r.id)}>
                      <h4><Cpu size={15} />{r.title} {r.recommended && <span className="tag accent">{t("models.best_for_you")}</span>}{onDrive(r) && <span className="tag ok">{t("common.installed")}</span>}{brain === r.id && <Check size={15} style={{ marginInlineStart: "auto", color: "var(--accent)" }} />}</h4>
                      <p>~{r.est_size_gb} GB{r.vision ? ` · ${t("models.vision")}` : ""}</p>
                      <PlanBadges plan={r.plan} />
                    </button>
                  ))}
                  <button className="btn ghost sm" style={{ width: "fit-content" }} onClick={() => setBrain("")}>{t("welcome.no_local_now")}</button>
                </div>
              </EnginePicker>
              <div className="label" style={{ marginTop: 6 }}>{t("welcome.extras")}</div>
              <div className="grid-3">
                <button className={`option ${extras.voice ? "on" : ""}`} onClick={() => setExtras({ ...extras, voice: !extras.voice })} disabled={!voice}>
                  <h4><Volume2 size={15} />{t("welcome.voice")}</h4><p>{voice ? `${voice.label} · ${voice.size_mb} MB` : "—"}</p></button>
                <button className={`option ${extras.stt ? "on" : ""}`} onClick={() => setExtras({ ...extras, stt: !extras.stt })}>
                  <h4><Mic size={15} />{t("welcome.stt")}</h4><p>Whisper Turbo · 538 MB</p></button>
                <button className={`option ${extras.image ? "on" : ""}`} onClick={() => setExtras({ ...extras, image: !extras.image })}>
                  <h4><ImageIcon size={15} />{t("welcome.image")}</h4><p>Z-Image Turbo · ~7 GB</p></button>
              </div>
            </div>
            <div className="modal-foot"><button className="btn ghost" onClick={() => setStep(0)}><ArrowLeft size={16} />{t("common.back")}</button>
              <button className="btn primary" disabled={busy} onClick={install}>
                {(local && brain) || extras.voice || extras.stt || extras.image ? <><Download size={16} />{t("welcome.download")}</> : <>{t("common.next")}<ArrowRight size={16} /></>}</button></div>
          </>
        )}

        {step === 2 && (
          <>
            <div className="modal-head"><h2><Lock size={20} /> {t("welcome.vault")}</h2><p className="muted">{t("welcome.vault_text")}</p></div>
            <div className="modal-body stack">
              <div className="grid-2">
                <Field label={t("vault.new_password")}><input className="input" type="password" autoComplete="new-password" value={pw.a} onChange={(e) => setPw({ ...pw, a: e.target.value })} /></Field>
                <Field label={t("vault.repeat")}><input className="input" type="password" autoComplete="new-password" value={pw.b} onChange={(e) => setPw({ ...pw, b: e.target.value })} /></Field>
              </div>
              <Callout kind="warn">{t("vault.no_recovery")}</Callout>
            </div>
            <div className="modal-foot"><button className="btn ghost" onClick={() => setStep(1)}><ArrowLeft size={16} />{t("common.back")}</button>
              <div className="row">
                <button className="btn ghost" onClick={() => { setPw({ a: "", b: "" }); setStep(3); }}>{t("welcome.later")}</button>
                <button className="btn primary" disabled={!pw.a || pw.a !== pw.b || pw.a.length < 8} onClick={() => setStep(3)}>{t("common.next")}<ArrowRight size={16} /></button>
              </div></div>
          </>
        )}

        {step === 3 && (
          <>
            <div className="modal-head"><PartyPopper size={38} style={{ color: "var(--accent)" }} /><h2 style={{ marginTop: 8 }}>{t("welcome.done")}</h2><p className="muted">{jobs.length ? t("welcome.downloading") : t("welcome.models_text")}</p></div>
            <div className="modal-body stack" style={{ maxHeight: 300, overflow: "auto" }}>
              {jobs.map((j) => <DownloadRow key={j.id} job={j} />)}
              {!jobs.length && <Callout kind="info">{t("welcome.models_hint")}</Callout>}
            </div>
            <div className="modal-foot"><button className="btn ghost" onClick={() => finish(true)}>{t("welcome.pick_models")}</button>
              <button className="btn primary lg" onClick={() => finish(false)}>{t("welcome.go")}<ArrowRight size={18} /></button></div>
          </>
        )}
      </div>
    </div>
  );
}
