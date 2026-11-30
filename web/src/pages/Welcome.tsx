import { ArrowLeft, ArrowRight, Boxes, Globe2, Lock, PartyPopper } from "lucide-react";
import { useState } from "react";
import { api } from "../api";
import { Callout, Field } from "../components/ui";
import { UI_LANGUAGES } from "../i18n";
import { useStore } from "../store";

const STEPS = 3;

/** First run: language, a look at this computer, optional encryption. Models are
 *  never forced - they are picked from Hugging Face on the Models page. */
export default function Welcome() {
  const { t, system, save, fail, refresh, go, lang } = useStore();
  const [step, setStep] = useState(0);
  const [pw, setPw] = useState({ a: "", b: "" });
  const hw = system?.hardware;

  const pickLanguage = (code: string) => save({ ui_language: code, user_language: code.split("-")[0] }).catch(fail);

  const finish = async (toModels: boolean) => {
    if (pw.a) {
      if (pw.a !== pw.b || pw.a.length < 8) return fail(new Error(t("vault.mismatch")));
      try { await api.post("/api/vault/setup", { password: pw.a }); } catch (e) { return fail(e); }
    }
    await save({ onboarded: true, translate_chat: !lang.startsWith("en") });
    await refresh();
    if (toModels) go("models");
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
            <div className="modal-head"><h2><Lock size={20} /> {t("welcome.vault")}</h2><p className="muted">{t("welcome.vault_text")}</p></div>
            <div className="modal-body stack">
              <div className="grid-2">
                <Field label={t("vault.new_password")}><input className="input" type="password" autoComplete="new-password" value={pw.a} onChange={(e) => setPw({ ...pw, a: e.target.value })} /></Field>
                <Field label={t("vault.repeat")}><input className="input" type="password" autoComplete="new-password" value={pw.b} onChange={(e) => setPw({ ...pw, b: e.target.value })} /></Field>
              </div>
              <Callout kind="warn">{t("vault.no_recovery")}</Callout>
            </div>
            <div className="modal-foot"><button className="btn ghost" onClick={() => setStep(0)}><ArrowLeft size={16} />{t("common.back")}</button>
              <div className="row">
                <button className="btn ghost" onClick={() => { setPw({ a: "", b: "" }); setStep(2); }}>{t("welcome.later")}</button>
                <button className="btn primary" disabled={!pw.a || pw.a !== pw.b || pw.a.length < 8} onClick={() => setStep(2)}>{t("common.next")}<ArrowRight size={16} /></button>
              </div></div>
          </>
        )}

        {step === 2 && (
          <>
            <div className="modal-head"><PartyPopper size={38} style={{ color: "var(--accent)" }} /><h2 style={{ marginTop: 8 }}>{t("welcome.done")}</h2><p className="muted">{t("welcome.models_text")}</p></div>
            <div className="modal-body stack">
              <Callout kind="info" icon={<Boxes size={17} />}>{t("welcome.models_hint")}</Callout>
            </div>
            <div className="modal-foot"><button className="btn ghost" onClick={() => finish(false)}>{t("welcome.go")}</button>
              <button className="btn primary lg" onClick={() => finish(true)}>{t("welcome.pick_models")}<ArrowRight size={18} /></button></div>
          </>
        )}
      </div>
    </div>
  );
}
