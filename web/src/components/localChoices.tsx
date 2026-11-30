import { Download, Loader2 } from "lucide-react";
import { useEffect, useState } from "react";
import { api } from "../api";
import type { LocalModel } from "../api";
import { useStore } from "../store";

function Loading() {
  return <div className="row"><Loader2 size={14} className="spin" /></div>;
}

interface CatalogItem { id: string; title?: string; name?: string; installed: boolean; lang?: string }

/** Which model on the drive the chat uses. */
export function LocalChat() {
  const { t, prefs, save, fail, go } = useStore();
  const [models, setModels] = useState<LocalModel[] | null>(null);
  const [active, setActive] = useState("");
  useEffect(() => {
    api.get<{ items: LocalModel[]; active: string }>("/api/llm/models").then((r) => { setModels(r.items); setActive(r.active); }).catch(() => setModels([]));
  }, [prefs?.llm_model]);
  if (models === null) return <Loading />;  // reading the drive; do not claim it is empty yet
  if (!models.length) {
    return <div className="row between"><span className="faint">{t("engines.no_local_chat")}</span>
      <button className="btn sm" onClick={() => go("models")}><Download size={14} />{t("engines.get_models")}</button></div>;
  }
  return (
    <div className="row nowrap">
      <select className="select" value={prefs?.llm_model || ""} onChange={(e) => save({ llm_model: e.target.value }).catch(fail)}>
        <option value="">{t("engines.auto_best", { name: models.find((m) => m.id === active)?.name || "" })}</option>
        {models.map((m) => <option key={m.id} value={m.id}>{m.name} · {m.quant} · {m.size_gb} GB</option>)}
      </select>
      <button className="btn sm ghost" onClick={() => go("models")} title={t("engines.get_models")}><Download size={14} /></button>
    </div>
  );
}

/** Which image model pack generates images. */
export function LocalImage() {
  const { t, prefs, save, fail, go } = useStore();
  const [packs, setPacks] = useState<CatalogItem[] | null>(null);
  useEffect(() => { api.get<{ items: CatalogItem[] }>("/api/hub/image-packs").then((r) => setPacks(r.items.filter((p) => p.installed))).catch(() => setPacks([])); }, []);
  if (packs === null) return <Loading />;
  if (!packs.length) {
    return <div className="row between"><span className="faint">{t("engines.no_local_image")}</span>
      <button className="btn sm" onClick={() => go("image")}><Download size={14} />{t("engines.get_models")}</button></div>;
  }
  return (
    <select className="select" value={prefs?.image_pack || ""} onChange={(e) => save({ image_pack: e.target.value }).catch(fail)}>
      <option value="">{t("common.auto")}</option>
      {packs.map((p) => <option key={p.id} value={p.id}>{p.title || p.id}</option>)}
    </select>
  );
}

/** Which installed voice reads text aloud (or the speech-recognition model). */
export function LocalVoice({ kind }: { kind: "voices" | "stt" }) {
  const { t, prefs, save, fail, go } = useStore();
  const [items, setItems] = useState<CatalogItem[] | null>(null);
  useEffect(() => { api.get<Record<string, CatalogItem[]>>("/api/voice/catalog").then((r) => setItems((r[kind] || []).filter((v) => v.installed))).catch(() => setItems([])); }, [kind]);
  const field = kind === "voices" ? "tts_voice" : "stt_model";
  if (items === null) return <Loading />;
  if (!items.length) {
    return <div className="row between"><span className="faint">{t(kind === "voices" ? "engines.no_local_voice" : "engines.no_local_stt")}</span>
      <button className="btn sm" onClick={() => go("voice")}><Download size={14} />{t("engines.get_models")}</button></div>;
  }
  return (
    <select className="select" value={(prefs?.[field] as string) || ""} onChange={(e) => save({ [field]: e.target.value }).catch(fail)}>
      <option value="">{t(kind === "voices" ? "video.voice_auto" : "common.auto")}</option>
      {items.map((v) => <option key={v.id} value={v.id}>{(v.title || v.name || v.id).replace(/^vits-piper-/, "")}</option>)}
    </select>
  );
}
