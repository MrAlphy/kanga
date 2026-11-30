import { ArrowLeft, ArrowRight, Check, Cpu, Image as ImageIcon, Lock, Mic, PartyPopper, Server } from "lucide-react";
import { useEffect, useState } from "react";
import { api, fmtCtx } from "../api";
import { Callout, DownloadRow, Field } from "../components/ui";
import { useStore } from "../store";
import { PlanBadges } from "./Models";

interface Rec { id: string; title: string; est_size_gb: number; recommended: boolean; plan: import("../api").Plan; vision: boolean }

const STEPS = 5;

export default function Welcome() {
  const { t, system, save, fail, live, refresh, prefs } = useStore();
  const [step, setStep] = useState(0);
  const [recs, setRecs] = useState<Rec[]>([]);
  const [brain, setBrain] = useState("");
  const [detected, setDetected] = useState<{ ollama: string[]; lmstudio: string[] }>({ ollama: [], lmstudio: [] });
  const [extras, setExtras] = useState({ voice_tr: true, voice_en: false, stt: true, image: false });
  const [pw, setPw] = useState({ a: "", b: "" });
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api.get<{ items: Rec[] }>("/api/hub/recommend").then((r) => {
      setRecs(r.items);
      setBrain((b) => b || r.items.find((x) => x.recommended)?.id || "");
    }).catch(() => {});
    api.get<typeof detected>("/api/llm/detect").then(setDetected).catch(() => {});
  }, []);

  const hw = system?.hardware;
  const jobs = live.downloads.filter((d) => ["queued", "running", "verifying", "paused", "error"].includes(d.status));
  const top = recs.filter((r) => r.plan.fits).slice(0, 4);

  const installAll = async () => {
    setBusy(true);
    try {
      if (brain === "ollama" || brain === "lmstudio") await save({ llm_backend: brain });
      else if (brain) { await save({ llm_backend: "local" }); await api.post("/api/hub/install", { id: brain }); }
      if (extras.voice_tr) await api.post("/api/voice/install", { id: "vits-piper-tr_TR-fahrettin-medium" });
      if (extras.voice_en) await api.post("/api/voice/install", { id: "vits-piper-en_US-lessac-high" });
      if (extras.stt) await api.post("/api/voice/install", { id: "sherpa-onnx-whisper-turbo" });
      if (extras.image) await api.post("/api/hub/image-install", { id: "z-image-turbo" });
      setStep(3);
    } catch (e) { fail(e); } finally { setBusy(false); }
  };

  const finish = async () => {
    if (pw.a) {
      if (pw.a !== pw.b || pw.a.length < 8) return fail(new Error(t("vault.mismatch")));
      try { await api.post("/api/vault/setup", { password: pw.a }); } catch (e) { return fail(e); }
    }
    await save({ onboarded: true, translate_chat: prefs?.user_language !== "en" });
    refresh();
  };

  return (
    <div className="backdrop">
      <div className="modal" style={{ width: "min(780px, 100%)" }}>
        <div className="row" style={{ gap: 6, padding: "20px 26px 0" }}>
          {Array.from({ length: STEPS }, (_, i) => <span key={i} style={{ flex: 1, height: 4, borderRadius: 4, background: i <= step ? "var(--grad)" : "var(--line)" }} />)}
        </div>

        {step === 0 && (
          <>
            <div className="modal-head"><img className="hero-mark" src="/icon.svg" alt="" /><h2 style={{ marginTop: 12 }}>{t("welcome.title")}</h2><p className="muted">{t("welcome.text")}</p></div>
            <div className="modal-body stack">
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
            <div className="modal-body stack">
              {top.map((r) => (
                <button key={r.id} className={`option ${brain === r.id ? "on" : ""}`} onClick={() => setBrain(r.id)}>
                  <h4><Cpu size={16} />{r.title} {r.recommended && <span className="tag accent">{t("models.best_for_you")}</span>}{brain === r.id && <Check size={15} style={{ marginLeft: "auto", color: "var(--accent)" }} />}</h4>
                  <p>~{r.est_size_gb} GB · {t("welcome.ctx", { ctx: fmtCtx(r.plan.ctx) })}{r.vision ? ` · ${t("models.vision")}` : ""}</p>
                  <PlanBadges plan={r.plan} />
                </button>
              ))}
              {(["ollama", "lmstudio"] as const).filter((k) => detected[k].length).map((k) => (
                <button key={k} className={`option ${brain === k ? "on" : ""}`} onClick={() => setBrain(k)}>
                  <h4><Server size={16} />{t(`backend.${k}`)} <span className="tag ok">{t("models.detected", { n: detected[k].length })}</span></h4>
                  <p>{t("welcome.use_existing")}</p>
                </button>
              ))}
            </div>
            <div className="modal-foot"><button className="btn ghost" onClick={() => setStep(0)}><ArrowLeft size={16} />{t("common.back")}</button><button className="btn primary" disabled={!brain} onClick={() => setStep(2)}>{t("common.next")}<ArrowRight size={16} /></button></div>
          </>
        )}

        {step === 2 && (
          <>
            <div className="modal-head"><h2>{t("welcome.extras")}</h2><p className="muted">{t("welcome.extras_text")}</p></div>
            <div className="modal-body grid-2">
              {([["voice_tr", Mic, "welcome.voice_tr", "64 MB"], ["voice_en", Mic, "welcome.voice_en", "110 MB"], ["stt", Mic, "welcome.stt", "538 MB"], ["image", ImageIcon, "welcome.image", "~7 GB"]] as const).map(([key, Icon, label, size]) => (
                <button key={key} className={`option ${extras[key] ? "on" : ""}`} onClick={() => setExtras({ ...extras, [key]: !extras[key] })}>
                  <h4><Icon size={16} />{t(label)}{extras[key] && <Check size={15} style={{ marginLeft: "auto", color: "var(--accent)" }} />}</h4>
                  <p>{t(`${label}_desc`)} · {size}</p>
                </button>
              ))}
            </div>
            <div className="modal-foot"><button className="btn ghost" onClick={() => setStep(1)}><ArrowLeft size={16} />{t("common.back")}</button>
              <button className="btn primary" disabled={busy} onClick={installAll}>{t("welcome.download")}<ArrowRight size={16} /></button></div>
          </>
        )}

        {step === 3 && (
          <>
            <div className="modal-head"><h2><Lock size={20} /> {t("welcome.vault")}</h2><p className="muted">{t("welcome.vault_text")}</p></div>
            <div className="modal-body stack">
              <div className="grid-2">
                <Field label={t("vault.new_password")}><input className="input" type="password" value={pw.a} onChange={(e) => setPw({ ...pw, a: e.target.value })} /></Field>
                <Field label={t("vault.repeat")}><input className="input" type="password" value={pw.b} onChange={(e) => setPw({ ...pw, b: e.target.value })} /></Field>
              </div>
              <Callout kind="warn">{t("vault.no_recovery")}</Callout>
            </div>
            <div className="modal-foot"><button className="btn ghost" onClick={() => { setPw({ a: "", b: "" }); setStep(4); }}>{t("welcome.later")}</button>
              <button className="btn primary" disabled={!pw.a || pw.a !== pw.b || pw.a.length < 8} onClick={() => setStep(4)}>{t("common.next")}<ArrowRight size={16} /></button></div>
          </>
        )}

        {step === 4 && (
          <>
            <div className="modal-head"><PartyPopper size={38} style={{ color: "var(--accent)" }} /><h2 style={{ marginTop: 8 }}>{t("welcome.done")}</h2><p className="muted">{jobs.length ? t("welcome.downloading") : t("welcome.done_text")}</p></div>
            <div className="modal-body stack" style={{ maxHeight: 320, overflow: "auto" }}>{jobs.map((j) => <DownloadRow key={j.id} job={j} />)}</div>
            <div className="modal-foot"><span /><button className="btn primary lg" onClick={finish}>{t("welcome.go")}<ArrowRight size={18} /></button></div>
          </>
        )}
      </div>
    </div>
  );
}
