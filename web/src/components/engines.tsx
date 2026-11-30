import { Check, Cloud, Cpu, ExternalLink, KeyRound } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import type { ReactNode } from "react";
import { api } from "../api";
import { useStore } from "../store";

export type KeyName = "openai_key" | "image_api_key" | "tts_api_key" | "stt_api_key" | "pexels_key" | "pixabay_key";

let cache: Record<string, string> | null = null;
const listeners = new Set<(k: Record<string, string>) => void>();

/** Masked API keys ("••••1234" or ""), shared by every component that shows one. */
export function useKeys() {
  const [keys, setKeys] = useState<Record<string, string>>(cache || {});
  const reload = useCallback(async () => {
    try {
      cache = await api.get<Record<string, string>>("/api/keys");
      listeners.forEach((fn) => fn(cache!));
    } catch { /* vault locked */ }
  }, []);
  useEffect(() => {
    listeners.add(setKeys);
    if (!cache) reload();
    return () => { listeners.delete(setKeys); };
  }, [reload]);
  return { keys, reload };
}

/** A write-only key field: the stored key is never sent back to the browser. */
export function KeyField({ name, label, link }: { name: KeyName; label?: ReactNode; link?: string }) {
  const { t, fail, toast } = useStore();
  const { keys, reload } = useKeys();
  const [value, setValue] = useState("");
  const saved = keys[name] || "";
  const store = async (next: string) => {
    try {
      await api.post("/api/settings", { [name]: next });
      setValue("");
      await reload();
      toast(next ? t("keys.saved") : t("keys.removed"));
    } catch (e) { fail(e); }
  };
  return (
    <div className="field">
      <label className="row between nowrap">
        <span className="row nowrap" style={{ gap: 6 }}><KeyRound size={13} />{label ?? t("keys.api_key")}</span>
        {link && <a className="faint row nowrap" style={{ gap: 4 }} href={link} target="_blank" rel="noreferrer">{t("keys.get_key")}<ExternalLink size={12} /></a>}
      </label>
      <div className="row nowrap">
        <input className="input" type="password" autoComplete="off" spellCheck={false} value={value}
          placeholder={saved ? `${t("keys.saved_as")} ${saved}` : t("keys.paste")}
          onChange={(e) => setValue(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter" && value.trim()) store(value.trim()); }} />
        <button className="btn sm" disabled={!value.trim()} onClick={() => store(value.trim())}><Check size={14} /></button>
        {saved && <button className="btn sm ghost danger" onClick={() => store("")}>{t("common.delete")}</button>}
      </div>
    </div>
  );
}

/** Local-or-cloud switch used by every engine. */
export function EngineSwitch<T extends string>({ value, options, onChange }: {
  value: T; options: { id: T; label: string; desc?: string; cloud?: boolean }[]; onChange: (v: T) => void;
}) {
  return (
    <div className={`grid-${Math.min(options.length, 3)}`}>
      {options.map((o) => (
        <button key={o.id} type="button" className={`option ${value === o.id ? "on" : ""}`} onClick={() => onChange(o.id)}>
          <h4>{o.cloud ? <Cloud size={15} /> : <Cpu size={15} />}{o.label}{value === o.id && <Check size={14} style={{ marginInlineStart: "auto", color: "var(--accent)" }} />}</h4>
          {o.desc && <p>{o.desc}</p>}
        </button>
      ))}
    </div>
  );
}
