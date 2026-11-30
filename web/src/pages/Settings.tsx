import { AudioLines, Clapperboard, Image as ImageIcon, KeyRound, Languages, Lock, Mic, Palette, Plus, ShieldCheck, Trash2, UserRound } from "lucide-react";
import { useEffect, useState } from "react";
import { api } from "../api";
import type { Prefs } from "../api";
import { EngineSwitch, KeyField } from "../components/engines";
import { Callout, Field, Switch } from "../components/ui";
import { BRIDGE_LANGUAGES, UI_LANGUAGES, languageName } from "../i18n";
import { useStore } from "../store";

interface Persona { id: string; name: string; prompt: string; custom?: boolean }
interface Pack { id: string; title: string; installed: boolean }

/** A text setting that saves when the field loses focus. */
function TextSetting({ label, value, field, placeholder, hint }: { label: string; value: string; field: keyof Prefs; placeholder?: string; hint?: string }) {
  const { save, fail } = useStore();
  return (
    <Field label={label} hint={hint}>
      <input className="input" defaultValue={value} placeholder={placeholder} spellCheck={false}
        onBlur={(e) => e.target.value.trim() !== value && save({ [field]: e.target.value.trim() } as Partial<Prefs>).catch(fail)} />
    </Field>
  );
}

export default function SettingsPage() {
  const { t, prefs, save, status, refresh, fail, toast, lang } = useStore();
  const [pw, setPw] = useState({ a: "", b: "", old: "" });
  const [personas, setPersonas] = useState<Persona[]>([]);
  const [packs, setPacks] = useState<Pack[]>([]);
  const vault = status?.vault;

  useEffect(() => {
    api.get<{ items: Persona[] }>("/api/personas").then((r) => setPersonas(r.items.filter((p) => p.custom))).catch(() => {});
    api.get<{ items: Pack[] }>("/api/hub/image-packs").then((r) => setPacks(r.items.filter((p) => p.installed))).catch(() => {});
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
            <select className="select" value={prefs.ui_language || "en"} onChange={(e) => set({ ui_language: e.target.value })}>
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

      <section className="card stack">
        <h3 className="card-title"><ImageIcon size={16} />{t("engines.image")}</h3>
        <EngineSwitch value={prefs.image_engine} onChange={(v) => set({ image_engine: v })} options={[
          { id: "local", label: t("engines.local"), desc: t("engines.image_local") },
          { id: "api", label: t("engines.api"), desc: t("engines.image_api"), cloud: true }]} />
        {prefs.image_engine === "local" ? (
          packs.length > 1 && (
            <Field label={t("engines.image_pack")}>
              <select className="select" value={prefs.image_pack} onChange={(e) => set({ image_pack: e.target.value })}>
                <option value="">{t("common.auto")}</option>
                {packs.map((p) => <option key={p.id} value={p.id}>{p.title}</option>)}
              </select>
            </Field>
          )
        ) : (
          <div className="grid-3">
            <TextSetting label={t("models.server_url")} value={prefs.image_api_url} field="image_api_url" />
            <TextSetting label={t("models.model")} value={prefs.image_api_model} field="image_api_model" placeholder="gpt-image-1" />
            <KeyField name="image_api_key" link="https://platform.openai.com/api-keys" />
          </div>
        )}
      </section>

      <section className="card stack">
        <h3 className="card-title"><AudioLines size={16} />{t("engines.tts")}</h3>
        <EngineSwitch value={prefs.tts_engine} onChange={(v) => set({ tts_engine: v })} options={[
          { id: "local", label: t("engines.local"), desc: t("engines.tts_local") },
          { id: "openai", label: "OpenAI", desc: t("engines.tts_openai"), cloud: true },
          { id: "elevenlabs", label: "ElevenLabs", desc: t("engines.tts_elevenlabs"), cloud: true }]} />
        {prefs.tts_engine === "openai" && (
          <div className="grid-2">
            <TextSetting label={t("models.server_url")} value={prefs.tts_api_url} field="tts_api_url" />
            <TextSetting label={t("models.model")} value={prefs.tts_api_model} field="tts_api_model" placeholder="gpt-4o-mini-tts" />
            <TextSetting label={t("engines.voice")} value={prefs.tts_api_voice} field="tts_api_voice" placeholder="alloy, nova, onyx, shimmer…" />
            <KeyField name="tts_api_key" link="https://platform.openai.com/api-keys" />
          </div>
        )}
        {prefs.tts_engine === "elevenlabs" && (
          <div className="grid-3">
            <TextSetting label={t("engines.voice_id")} value={prefs.tts_api_voice} field="tts_api_voice" placeholder="21m00Tcm4TlvDq8ikWAM" />
            <TextSetting label={t("models.model")} value={prefs.tts_api_model} field="tts_api_model" placeholder="eleven_multilingual_v2" />
            <KeyField name="tts_api_key" link="https://elevenlabs.io/app/settings/api-keys" />
          </div>
        )}
      </section>

      <section className="card stack">
        <h3 className="card-title"><Mic size={16} />{t("engines.stt")}</h3>
        <EngineSwitch value={prefs.stt_engine} onChange={(v) => set({ stt_engine: v })} options={[
          { id: "local", label: t("engines.local"), desc: t("engines.stt_local") },
          { id: "api", label: t("engines.api"), desc: t("engines.stt_api"), cloud: true }]} />
        {prefs.stt_engine === "api" && (
          <div className="grid-3">
            <TextSetting label={t("models.server_url")} value={prefs.stt_api_url} field="stt_api_url" />
            <TextSetting label={t("models.model")} value={prefs.stt_api_model} field="stt_api_model" placeholder="whisper-1" />
            <KeyField name="stt_api_key" link="https://platform.openai.com/api-keys" />
          </div>
        )}
      </section>

      <section className="card stack">
        <h3 className="card-title"><Clapperboard size={16} />{t("engines.stock")}</h3>
        <p className="muted" style={{ margin: 0 }}>{t("engines.stock_text")}</p>
        <div className="grid-2">
          <KeyField name="pexels_key" label="Pexels" link="https://www.pexels.com/api/" />
          <KeyField name="pixabay_key" label="Pixabay" link="https://pixabay.com/api/docs/" />
        </div>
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
