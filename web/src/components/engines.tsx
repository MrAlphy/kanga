import { Check, Cloud, Cpu, ExternalLink, KeyRound, Link2, Loader2 } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import { api } from "../api";
import type { EngineCap, EngineConfig } from "../api";
import { useStore } from "../store";

export interface Provider { name: string; url: string; caps: string[]; key_url: string; suggest: Record<string, string[]>; voices: string[]; has_key: boolean }

let keyCache: Record<string, string> | null = null;
let providerCache: Record<string, Provider> | null = null;
const keyListeners = new Set<(k: Record<string, string>) => void>();
const providerListeners = new Set<(p: Record<string, Provider>) => void>();

/** Masked API keys ("••••1234"), shared by every component that shows one. */
export function useKeys() {
  const [keys, setKeys] = useState<Record<string, string>>(keyCache || {});
  const reload = useCallback(async () => {
    try {
      keyCache = await api.get<Record<string, string>>("/api/keys");
      keyListeners.forEach((fn) => fn(keyCache!));
      providerCache = (await api.get<{ providers: Record<string, Provider> }>("/api/cloud")).providers;
      providerListeners.forEach((fn) => fn(providerCache!));
    } catch { /* vault locked */ }
  }, []);
  useEffect(() => {
    keyListeners.add(setKeys);
    if (!keyCache) reload();
    return () => { keyListeners.delete(setKeys); };
  }, [reload]);
  return { keys, reload };
}

/** The cloud provider catalogue (names, capabilities, key links, model suggestions). */
export function useProviders() {
  const [providers, setProviders] = useState<Record<string, Provider>>(providerCache || {});
  useEffect(() => {
    providerListeners.add(setProviders);
    if (!providerCache) api.get<{ providers: Record<string, Provider> }>("/api/cloud").then((r) => {
      providerCache = r.providers;
      providerListeners.forEach((fn) => fn(r.providers));
    }).catch(() => {});
    return () => { providerListeners.delete(setProviders); };
  }, []);
  return providers;
}

/** A write-only key field: the stored key is never sent back to the browser. */
export function KeyField({ name, label, link }: { name: string; label?: ReactNode; link?: string }) {
  const { t, fail, toast } = useStore();
  const { keys, reload } = useKeys();
  const [value, setValue] = useState("");
  const saved = keys[name] || "";
  const busy = useRef(false);
  const store = useCallback(async (next: string) => {
    if (busy.current) return;  // a click on the button also blurs the field: save once
    busy.current = true;
    try {
      await api.post("/api/settings", { [name]: next });
      setValue("");
      await reload();
      toast(next ? t("keys.saved") : t("keys.removed"));
    } catch (e) { fail(e); } finally { busy.current = false; }
  }, [name, reload, t, toast, fail]);
  const row = useRef<HTMLDivElement | null>(null);
  return (
    <div className="field">
      <label className="row between nowrap">
        <span className="row nowrap" style={{ gap: 6 }}><KeyRound size={13} />{label ?? t("keys.api_key")}</span>
        {link && <a className="faint row nowrap" style={{ gap: 4 }} href={link} target="_blank" rel="noreferrer noopener">{t("keys.get_key")}<ExternalLink size={12} /></a>}
      </label>
      <div className="row nowrap" ref={row}>
        <input className="input" type="password" autoComplete="off" spellCheck={false} value={value}
          placeholder={saved ? `${t("keys.saved_as")} ${saved}` : t("keys.paste")}
          onChange={(e) => setValue(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter" && value.trim()) store(value.trim()); }}
          onPaste={(e) => {  // a pasted key is saved right away - no Enter needed
            const pasted = e.clipboardData.getData("text").trim();
            if (pasted && !value) { e.preventDefault(); setValue(pasted); store(pasted); }
          }}
          onBlur={(e) => {  // leaving the field saves it (but not when moving to its own buttons)
            if (value.trim() && !row.current?.contains(e.relatedTarget as Node | null)) store(value.trim());
          }} />
        <button className="btn sm" disabled={!value.trim()} onClick={() => store(value.trim())}><Check size={14} /></button>
        {saved && <button className="btn sm ghost danger" onClick={() => store("")}>{t("common.delete")}</button>}
      </div>
    </div>
  );
}

/**
 * Text that saves itself a moment after typing stops and when the field is left.
 * Each text is sent once (no loops when the server stores something else), and the
 * field is not reset from the saved value while the user is typing in it.
 */
function useAutoText(value: string, onSave: (v: string) => void) {
  const [draft, setDraft] = useState(value);
  const onSaveRef = useRef(onSave);
  onSaveRef.current = onSave;
  const sent = useRef<string | null>(null);
  const focused = useRef(false);
  useEffect(() => { if (!focused.current) setDraft(value); }, [value]);
  const send = useCallback((text: string) => {
    const next = text.trim();
    if (next === value || next === sent.current) return;
    sent.current = next;
    onSaveRef.current(next);
  }, [value]);
  useEffect(() => {
    const id = setTimeout(() => send(draft), 900);
    return () => clearTimeout(id);
  }, [draft, send]);
  return {
    value: draft,
    onChange: (e: { target: { value: string } }) => setDraft(e.target.value),
    onFocus: () => { focused.current = true; },
    onBlur: () => { focused.current = false; send(draft); },
  };
}

function AutoInput({ value, onSave, placeholder, list }: { value: string; onSave: (v: string) => void; placeholder?: string; list?: string }) {
  const field = useAutoText(value, onSave);
  return <input className="input" list={list} placeholder={placeholder} spellCheck={false} {...field} />;
}

const BASE: Record<EngineCap, "chat" | "image" | "tts" | "stt"> = {
  chat: "chat", image: "image", tts: "tts", stt: "stt", video_script: "chat", video_voice: "tts", video_image: "image",
};

/** Model field with live suggestions from the provider's /models endpoint. */
function ModelField({ provider, cap, url, value, onSave }: { provider: string; cap: string; url: string; value: string; onSave: (v: string) => void }) {
  const { t } = useStore();
  const providers = useProviders();
  const [models, setModels] = useState<string[]>([]);
  const [loading, setLoading] = useState(false);
  const field = useAutoText(value, onSave);
  const hasKey = providers[provider]?.has_key;
  useEffect(() => {
    let alive = true;
    setLoading(true);
    api.get<{ models: string[] }>(`/api/cloud/models?provider=${provider}${url ? `&url=${encodeURIComponent(url)}` : ""}`)
      .then((r) => { if (alive) setModels(r.models); }).catch(() => { if (alive) setModels([]); }).finally(() => alive && setLoading(false));
    return () => { alive = false; };
  }, [provider, url, hasKey]);
  const suggest = providers[provider]?.suggest?.[cap] || [];
  const options = [...new Set([...suggest, ...models])];
  const id = `models-${provider}-${cap}`;
  return (
    <div className="field">
      <label className="row between nowrap"><span>{t("models.model")}</span>{loading ? <Loader2 size={12} className="spin" /> : models.length ? <span className="faint">{t("engines.models_found", { n: models.length })}</span> : null}</label>
      <input className="input" list={id} placeholder={suggest[0] || t("engines.model_placeholder")} spellCheck={false} {...field}
        onKeyDown={(e) => { if (e.key === "Enter") (e.target as HTMLInputElement).blur(); }} />
      <datalist id={id}>{options.map((m) => <option key={m} value={m} />)}</datalist>
    </div>
  );
}

/**
 * Local-or-cloud picker for one capability. The local choice comes first
 * (its controls are passed as children), the cloud option right beneath it.
 */
export function EnginePicker({ cap, children, localLabel, localHint, compact }: {
  cap: EngineCap; children?: ReactNode; localLabel?: string; localHint?: string; compact?: boolean;
}) {
  const { t, prefs, save, fail } = useStore();
  const providers = useProviders();
  const base = BASE[cap];
  const entry: EngineConfig | undefined = prefs?.engines?.[cap];
  if (!prefs || !entry) return null;
  const isVideo = cap.startsWith("video_");
  const update = (changes: Partial<EngineConfig>) => save({ engines: { [cap]: { ...changes } } } as never).catch(fail);
  const available = Object.entries(providers).filter(([, p]) => p.caps.includes(base));
  const provider = providers[entry.provider];
  const baseEntry = prefs.engines[base];

  // a plain function (not a component) so the fields inside keep their state between renders
  const option = ({ mode, icon, title, hint, body }: { mode: EngineConfig["mode"]; icon: ReactNode; title: string; hint?: string; body?: ReactNode }) => (
    <div key={mode} className={`engine-opt ${entry.mode === mode ? "on" : ""}`}>
      <button type="button" className="engine-head" onClick={() => entry.mode !== mode && update({ mode })}>
        <span className="engine-radio" />{icon}<b>{title}</b>{hint && <span className="faint">{hint}</span>}
      </button>
      {entry.mode === mode && body && <div className="engine-body">{body}</div>}
    </div>
  );

  return (
    <div className={`engine-picker ${compact ? "compact" : ""}`}>
      {isVideo && (
        option({ mode: "inherit", icon: <Link2 size={14} />, title: t(`engines.same_as.${base}`),
          hint: baseEntry.mode === "local" ? t("engines.local") : providers[baseEntry.provider]?.name })
      )}
      {option({ mode: "local", icon: <Cpu size={14} />, title: localLabel || t("engines.local"), hint: localHint || t(`engines.${base}_local`), body: children })}
      {option({ mode: "api", icon: <Cloud size={14} />, title: t("engines.api"), hint: entry.mode === "api" && provider ? provider.name : t("engines.api_hint"), body: (
        <div className="stack" style={{ gap: 10 }}>
          <div className="grid-2">
            <div className="field">
              <label>{t("engines.provider")}</label>
              <select className="select" value={entry.provider} onChange={(e) => update({ provider: e.target.value, model: "", voice: "" })}>
                {available.map(([id, p]) => <option key={id} value={id}>{p.name}{p.has_key ? " ✓" : ""}</option>)}
              </select>
            </div>
            <ModelField provider={entry.provider} cap={base} url={entry.url} value={entry.model} onSave={(model) => update({ model })} />
          </div>
          {entry.provider === "custom" && (
            <div className="field">
              <label>{t("models.server_url")}</label>
              <AutoInput value={entry.url} placeholder="http://192.168.1.20:8080/v1"
                onSave={(url) => update({ url: url && !/^https?:\/\//i.test(url) ? `http://${url}` : url })} />
            </div>
          )}
          {base === "tts" && (
            <div className="field">
              <label>{entry.provider === "elevenlabs" ? t("engines.voice_id") : t("engines.voice")}</label>
              <AutoInput value={entry.voice} list={`voices-${cap}`} placeholder={provider?.voices?.[0] || ""} onSave={(voice) => update({ voice })} />
              <datalist id={`voices-${cap}`}>{(provider?.voices || []).map((v) => <option key={v} value={v} />)}</datalist>
            </div>
          )}
          <KeyField name={`provider:${entry.provider}`} label={`${t("keys.api_key")} · ${provider?.name || ""}`} link={provider?.key_url || undefined} />
        </div>
      ) })}
    </div>
  );
}
