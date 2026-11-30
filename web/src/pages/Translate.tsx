import { ArrowLeftRight, Copy, FileUp, Loader2, Volume2 } from "lucide-react";
import { useRef, useState } from "react";
import { api } from "../api";
import { BRIDGE_LANGUAGES, languageName } from "../i18n";
import { useDraft } from "../components/draft";
import { BrainChip } from "../components/brain";
import { useStore } from "../store";

export default function TranslatePage() {
  const { t, fail, toast, lang, prefs } = useStore();
  const [source, setSource] = useState("");
  const [result, setResult] = useState("");
  const [from, setFrom] = useState(prefs?.user_language || "tr");
  const [to, setTo] = useState(prefs?.user_language === "en" ? "tr" : "en");
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState("");
  useDraft("translate", { source, result, from, to }, (d) => {
    if (typeof d.source === "string") setSource(d.source);
    if (typeof d.result === "string") setResult(d.result);
    if (d.from) setFrom(d.from);
    if (d.to) setTo(d.to);
  });
  const fileInput = useRef<HTMLInputElement | null>(null);

  const run = async (text = source) => {
    if (!text.trim()) return;
    setBusy(true);
    try {
      // Long documents are translated paragraph-block by block to stay within context.
      const blocks: string[] = [];
      let buffer = "";
      for (const para of text.split(/\n{2,}/)) {
        if ((buffer + para).length > 3500 && buffer) { blocks.push(buffer); buffer = ""; }
        buffer += (buffer ? "\n\n" : "") + para;
      }
      if (buffer) blocks.push(buffer);
      const out: string[] = [];
      for (let i = 0; i < blocks.length; i++) {
        setProgress(blocks.length > 1 ? `${i + 1}/${blocks.length}` : "");
        out.push((await api.post<{ text: string }>("/api/translate", { text: blocks[i], target: to })).text);
        setResult(out.join("\n\n"));
      }
    } catch (e) { fail(e); } finally { setBusy(false); setProgress(""); }
  };

  const swap = () => { setFrom(to); setTo(from); setSource(result); setResult(source); };

  const speak = async () => {
    try { new Audio(URL.createObjectURL(await api.blob("/api/voice/tts", { text: result.slice(0, 4000) }))).play(); } catch (e) { fail(e); }
  };

  const select = (value: string, onChange: (v: string) => void) => (
    <select className="select" style={{ width: 200 }} value={value} onChange={(e) => onChange(e.target.value)}>
      {BRIDGE_LANGUAGES.map((c) => <option key={c} value={c}>{languageName(c, lang)}</option>)}
    </select>
  );

  return (
    <div className="page-inner">
      <div className="head"><div><h1>{t("translate.title")}</h1><p>{t("translate.subtitle")}</p></div><BrainChip /></div>
      <div className="row" style={{ marginBottom: 12 }}>
        {select(from, setFrom)}
        <button className="btn icon" onClick={swap}><ArrowLeftRight size={16} /></button>
        {select(to, setTo)}
        <span className="grow" />
        <button className="btn" onClick={() => fileInput.current?.click()}><FileUp size={15} />{t("translate.document")}</button>
        <input ref={fileInput} type="file" hidden onChange={async (e) => {
          const file = e.target.files?.[0]; e.target.value = "";
          if (!file) return;
          try {
            const doc = await api.raw<{ text: string }>(`/api/documents/extract?name=${encodeURIComponent(file.name)}`, file);
            setSource(doc.text); run(doc.text);
          } catch (err) { fail(err); }
        }} />
        <button className="btn primary" disabled={busy || !source.trim()} onClick={() => run()}>{busy ? <Loader2 size={15} className="spin" /> : null}{t("translate.run")} {progress}</button>
      </div>
      <div className="grid-2">
        <textarea className="textarea" style={{ minHeight: "60vh", fontSize: 15 }} placeholder={t("translate.placeholder")} value={source}
          onChange={(e) => setSource(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) run(); }} />
        <div className="stack">
          <textarea className="textarea" style={{ minHeight: "60vh", fontSize: 15 }} value={result} readOnly placeholder="…" />
          {result && (
            <div className="row">
              <button className="btn sm" onClick={() => navigator.clipboard.writeText(result).then(() => toast(t("common.copied")))}><Copy size={14} />{t("common.copy")}</button>
              <button className="btn sm" onClick={speak}><Volume2 size={14} />{t("chat.read_aloud")}</button>
              <button className="btn sm" onClick={() => api.post("/api/gallery", { text: result, title: result.slice(0, 60) }).then(() => toast(t("write.saved"))).catch(fail)}>{t("write.save")}</button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
