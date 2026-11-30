import { AudioLines, Clapperboard, Image as ImageIcon, KeyRound, Languages, Lock, MessageSquare, Mic, Palette, Plus, ShieldCheck, Trash2, UserRound } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import type { Prefs } from "../api";
import { EnginePicker, KeyField } from "../components/engines";
import { LocalChat, LocalImage, LocalVoice } from "../components/localChoices";
import { Callout, Field, Switch } from "../components/ui";
import { BRIDGE_LANGUAGES, UI_LANGUAGES, languageName } from "../i18n";
import { useStore } from "../store";

interface Persona { id: string; name: string; prompt: string; custom?: boolean }

export default function SettingsPage() {
  const { t, prefs, save, status, refresh, fail, toast, lang } = useStore();
  const [pw, setPw] = useState({ a: "", b: "", old: "" });
  const [personas, setPersonas] = useState<Persona[]>([]);
  const vault = status?.vault;

  useEffect(() => {
    api.get<{ items: Persona[] }>("/api/personas").then((r) => setPersonas(r.items.filter((p) => p.custom))).catch(() => {});
  }, []);

  const enableVault = async () => {
    if (pw.a.length < 8) return toast(t("error.vault.password_too_short"), "error");
    if (pw.a !== pw.b) return toast(t("vault.mismatch"), "error");
    if (!confirm(t("vault.enable_confirm"))) return;
    try {
      const r = await api.post<{ encrypted: number }>("/api/vault/setup", { password: pw.a });
      toast(t("vault.enabled", { n: r.encrypted }));
      setPw({ a: "", b: "", old: "" }); refresh();
    } catch (e) { fail(e); }
  };
  const changePassword = async () => {
    if (pw.a !== pw.b) return toast(t("vault.mismatch"), "error");
    try { await api.post("/api/vault/password", { old: pw.old, new: pw.a }); toast(t("vault.changed")); setPw({ a: "", b: "", old: "" }); } catch (e) { fail(e); }
  };
  const disableVault = async () => {
    if (!confirm(t("vault.disable_confirm"))) return;
    try { await api.post("/api/vault/disable", { password: pw.old }); toast(t("vault.disabled")); setPw({ a: "", b: "", old: "" }); refresh(); } catch (e) { fail(e); }
  };
  // personas save themselves a moment after typing stops
  const personasLoaded = useRef(false);
  useEffect(() => {
    if (!personasLoaded.current) { personasLoaded.current = personas.length > 0; return; }
    const id = setTimeout(() => api.post("/api/personas", { items: personas }).catch(() => {}), 900);
    return () => clearTimeout(id);
  }, [personas]);
  const savePersonas = (items: Persona[]) => {
    setPersonas(items);
    api.post("/api/personas", { items }).catch(fail);
  };
  const set = (changes: Partial<Prefs>) => save(changes).catch(fail);

  if (!prefs) return null;
  return (
    <div className="page-inner" style={{ maxWidth: 1000 }}>
      <div className="head"><div><h1>{t("settings.title")}</h1><p>{t("settings.subtitle")}</p></div></div>

      <section className="card stack">
        <h3 className="card-title"><Palette size={16} />{t("settings.appearance")}</h3>
        <div className="grid-2">
          <Field label={t("settings.ui_language")} hint={t("settings.ui_language_hint", { n: UI_LANGUAGES.length })}>
            <select className="select" value={prefs.ui_language || "en"} onChange={(e) => set({ ui_language: e.target.value, user_language: e.target.value.split(/[-_]/)[0] })}>
              {UI_LANGUAGES.map((l) => <option key={l.code} value={l.code}>{l.native}{l.native !== l.english ? ` — ${l.english}` : ""}</option>)}
            </select>
          </Field>
          <Field label={t("settings.theme")}>
            <select className="select" value={prefs.theme} onChange={(e) => set({ theme: e.target.value })}>
              {["system", "dark", "light"].map((v) => <option key={v} value={v}>{t(`theme.${v}`)}</option>)}
            </select>
          </Field>
        </div>
      </section>

      <section className="card stack">
        <h3 className="card-title"><Languages size={16} />{t("settings.bridge")}</h3>
        <p className="muted" style={{ margin: 0 }}>{t("settings.bridge_text")}</p>
        <div className="grid-2">
          <Field label={t("settings.your_language")}>
            <select className="select" value={prefs.user_language} onChange={(e) => set({ user_language: e.target.value })}>
              {BRIDGE_LANGUAGES.map((c) => <option key={c} value={c}>{languageName(c, lang)}</option>)}
            </select>
          </Field>
          <Field label={t("settings.model_language")}>
            <select className="select" value={prefs.model_language} onChange={(e) => set({ model_language: e.target.value })}>
              {BRIDGE_LANGUAGES.map((c) => <option key={c} value={c}>{languageName(c, lang)}</option>)}
            </select>
          </Field>
        </div>
        <div className="row">
          <Switch checked={prefs.translate_chat} onChange={(v) => set({ translate_chat: v })} label={t("settings.bridge_chat")} />
          <Switch checked={prefs.translate_image} onChange={(v) => set({ translate_image: v })} label={t("settings.bridge_image")} />
        </div>
      </section>

      <section className="card stack">
        <h3 className="card-title"><KeyRound size={16} />{t("engines.title")}</h3>
        <p className="muted" style={{ margin: 0 }}>{t("engines.text")}</p>
        <Callout kind={vault?.enabled ? "ok" : "warn"}>{vault?.enabled ? t("engines.keys_encrypted") : t("engines.keys_plain")}</Callout>
      </section>

      <div className="grid-2" style={{ alignItems: "start" }}>
        <section className="card stack">
          <h3 className="card-title"><MessageSquare size={16} />{t("engines.chat")}</h3>
          <EnginePicker cap="chat"><LocalChat /></EnginePicker>
        </section>
        <section className="card stack">
          <h3 className="card-title"><ImageIcon size={16} />{t("engines.image")}</h3>
          <EnginePicker cap="image"><LocalImage /></EnginePicker>
        </section>
        <section className="card stack">
          <h3 className="card-title"><AudioLines size={16} />{t("engines.tts")}</h3>
          <EnginePicker cap="tts"><LocalVoice kind="voices" /></EnginePicker>
        </section>
        <section className="card stack">
          <h3 className="card-title"><Mic size={16} />{t("engines.stt")}</h3>
          <EnginePicker cap="stt"><LocalVoice kind="stt" /></EnginePicker>
        </section>
      </div>

      <section className="card stack">
        <h3 className="card-title"><Clapperboard size={16} />{t("engines.video")}</h3>
        <p className="muted" style={{ margin: 0 }}>{t("engines.video_text")}</p>
        <div className="grid-3" style={{ alignItems: "start" }}>
          <div className="stack" style={{ gap: 6 }}><span className="label">{t("video.script_settings")}</span><EnginePicker cap="video_script" compact><LocalChat /></EnginePicker></div>
          <div className="stack" style={{ gap: 6 }}><span className="label">{t("video.audio_settings")}</span><EnginePicker cap="video_voice" compact><LocalVoice kind="voices" /></EnginePicker></div>
          <div className="stack" style={{ gap: 6 }}><span className="label">{t("video.ai_footage")}</span><EnginePicker cap="video_image" compact><LocalImage /></EnginePicker></div>
        </div>
        <span className="label">{t("engines.stock")}</span>
        <p className="muted" style={{ margin: 0 }}>{t("engines.stock_text")}</p>
        <div className="grid-2">
          <KeyField name="pexels_key" label="Pexels" link="https://www.pexels.com/api/" />
          <KeyField name="pixabay_key" label="Pixabay" link="https://pixabay.com/api/docs/" />
        </div>
        <span className="label">{t("engines.search")}</span>
        <p className="muted" style={{ margin: 0 }}>{t("engines.search_text")}</p>
        <KeyField name="brave_key" label="Brave Search API" link="https://api-dashboard.search.brave.com/app/keys" />
      </section>

      <section className="card stack">
        <h3 className="card-title"><ShieldCheck size={16} />{t("vault.title")}<span className="spacer" />
          <span className={`tag ${vault?.enabled ? "ok" : ""}`}>{vault?.enabled ? t("vault.on") : t("vault.off")}</span></h3>
        <p className="muted" style={{ margin: 0 }}>{t("vault.text")}</p>
        {!vault?.enabled ? (
          <>
            <div className="grid-2">
              <Field label={t("vault.new_password")}><input className="input" type="password" autoComplete="new-password" value={pw.a} onChange={(e) => setPw({ ...pw, a: e.target.value })} /></Field>
              <Field label={t("vault.repeat")}><input className="input" type="password" autoComplete="new-password" value={pw.b} onChange={(e) => setPw({ ...pw, b: e.target.value })} /></Field>
            </div>
            <Callout kind="warn">{t("vault.no_recovery")}</Callout>
            <button className="btn primary" style={{ width: "fit-content" }} onClick={enableVault}><Lock size={15} />{t("vault.enable")}</button>
          </>
        ) : (
          <>
            <Field label={`${t("vault.auto_lock")} · ${prefs.vault_auto_lock_minutes ? `${prefs.vault_auto_lock_minutes} min` : t("common.off")}`}>
              <input type="range" min={0} max={120} step={5} value={prefs.vault_auto_lock_minutes} onChange={(e) => set({ vault_auto_lock_minutes: Number(e.target.value) })} />
            </Field>
            <div className="grid-3">
              <Field label={t("vault.current")}><input className="input" type="password" autoComplete="current-password" value={pw.old} onChange={(e) => setPw({ ...pw, old: e.target.value })} /></Field>
              <Field label={t("vault.new_password")}><input className="input" type="password" autoComplete="new-password" value={pw.a} onChange={(e) => setPw({ ...pw, a: e.target.value })} /></Field>
              <Field label={t("vault.repeat")}><input className="input" type="password" autoComplete="new-password" value={pw.b} onChange={(e) => setPw({ ...pw, b: e.target.value })} /></Field>
            </div>
            <div className="row">
              <button className="btn" disabled={!pw.old || !pw.a} onClick={changePassword}><KeyRound size={15} />{t("vault.change")}</button>
              <button className="btn danger" disabled={!pw.old} onClick={disableVault}>{t("vault.disable")}</button>
            </div>
          </>
        )}
      </section>

      <section className="card stack">
        <h3 className="card-title"><UserRound size={16} />{t("settings.personas")}<span className="spacer" />
          <button className="btn sm" onClick={() => savePersonas([...personas, { id: `p-${Date.now()}`, name: t("settings.new_persona"), prompt: "" }])}><Plus size={14} />{t("common.add")}</button></h3>
        <p className="muted" style={{ margin: 0 }}>{t("settings.personas_text")}</p>
        {personas.map((p, i) => (
          <div key={p.id} className="stack" style={{ gap: 6, borderTop: "1px solid var(--line)", paddingTop: 10 }}>
            <div className="row nowrap">
              <input className="input" value={p.name} onChange={(e) => setPersonas(personas.map((x, j) => (j === i ? { ...x, name: e.target.value } : x)))} onBlur={() => savePersonas(personas)} />
              <button className="btn ghost icon danger" onClick={() => savePersonas(personas.filter((_, j) => j !== i))}><Trash2 size={15} /></button>
            </div>
            <textarea className="textarea" rows={3} placeholder={t("settings.persona_prompt")} value={p.prompt}
              onChange={(e) => setPersonas(personas.map((x, j) => (j === i ? { ...x, prompt: e.target.value } : x)))} onBlur={() => savePersonas(personas)} />
          </div>
        ))}
      </section>

      <section className="card stack">
        <h3 className="card-title">{t("settings.about")}</h3>
        <span className="faint">Kanga {status?.version} · {t("settings.root")}: <span className="mono">{status?.root}</span></span>
        <div className="row">
          <button className="btn sm" onClick={() => set({ onboarded: false })}>{t("settings.rerun")}</button>
          <a className="btn sm ghost" href="/api/docs" target="_blank" rel="noreferrer">API</a>
        </div>
      </section>
    </div>
  );
}
