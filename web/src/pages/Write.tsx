import { Check, Copy, Download, Loader2, Replace, Save, Sparkles, Square, Wand2 } from "lucide-react";
import { useRef, useState } from "react";
import { api } from "../api";
import { Markdown } from "../components/Markdown";
import { BRIDGE_LANGUAGES, languageName } from "../i18n";
import { useDraft } from "../components/draft";
import { BrainChip } from "../components/brain";
import { useStore } from "../store";

const ACTIONS = ["improve", "shorten", "expand", "formal", "casual", "simplify", "bullets", "continue", "title", "email", "social", "translate", "custom"];
const KEY = "kanga.write.v1";

export default function WritePage() {
  const { t, fail, toast, lang, prefs } = useStore();
  const [text, setText] = useState(() => localStorage.getItem(KEY) || "");
  const [result, setResult] = useState("");
  const [action, setAction] = useState("improve");
  const [instruction, setInstruction] = useState("");
  const [target, setTarget] = useState(prefs?.user_language === "en" ? "tr" : "en");
  const [busy, setBusy] = useState(false);
  const [preview, setPreview] = useState(false);
  const editor = useRef<HTMLTextAreaElement | null>(null);
  const abort = useRef<AbortController | null>(null);

  useDraft("write", { text, result, action, instruction, target }, (d) => {
    if (typeof d.text === "string") setText(d.text);
    if (typeof d.result === "string") setResult(d.result);
    if (d.action) setAction(d.action);
    if (typeof d.instruction === "string") setInstruction(d.instruction);
    if (d.target) setTarget(d.target);
  });

  const selection = () => {
    const el = editor.current;
    if (!el || el.selectionStart === el.selectionEnd) return null;
    return { start: el.selectionStart, end: el.selectionEnd };
  };

  const run = async (name = action) => {
    const sel = selection();
    const source = sel ? text.slice(sel.start, sel.end) : text;
    if (!source.trim()) return toast(t("write.need_text"), "info");
    setAction(name); setResult(""); setBusy(true);
    abort.current = new AbortController();
    try {
      await api.stream("/api/write", { action: name, text: source, instruction, language: target }, (e) => {
        if (e.type === "delta") setResult((r) => r + (e.text || ""));
        if (e.type === "error") toast(t(e.key || "error.generic") + (e.detail ? ` — ${e.detail}` : ""), "error");
      }, abort.current.signal);
    } catch (e) {
      if (!(e instanceof DOMException)) fail(e);
    } finally { setBusy(false); }
  };

  const apply = () => {
    const sel = selection();
    if (action === "continue") setText((x) => `${x.trimEnd()} ${result.trim()}`);
    else if (sel) setText((x) => x.slice(0, sel.start) + result + x.slice(sel.end));
    else setText(result);
    setResult("");
  };

  const words = text.trim() ? text.trim().split(/\s+/).length : 0;
  const download = (name: string, body: string, type: string) => {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([body], { type }));
    a.download = name;
    a.click();
  };

  return (
    <div className="page-inner">
      <div className="head">
        <div><h1>{t("write.title")}</h1><p>{t("write.subtitle")}</p></div>
        <div className="row">
          <BrainChip />
          <button className="btn" onClick={() => setPreview(!preview)}>{preview ? t("write.edit") : t("write.preview")}</button>
          <button className="btn" onClick={() => api.post("/api/gallery", { text, title: text.split("\n")[0].slice(0, 60) }).then(() => toast(t("write.saved"))).catch(fail)}><Save size={15} />{t("write.save")}</button>
          <button className="btn" onClick={() => download("kanga.md", text, "text/markdown")}><Download size={15} />.md</button>
        </div>
      </div>
      <div className="split">
        <section className="card" style={{ padding: 0, overflow: "hidden" }}>
          {preview ? <div className="editor"><Markdown text={text || "…"} /></div> : (
            <textarea ref={editor} className="textarea editor" style={{ border: 0, borderRadius: 0, background: "transparent" }}
              placeholder={t("write.placeholder")} value={text} onChange={(e) => setText(e.target.value)} />
          )}
          <div className="row between faint" style={{ padding: "8px 16px", borderTop: "1px solid var(--line)" }}>
            <span>{t("write.stats", { words, chars: text.length })}</span>
            <span>{t("write.selection_hint")}</span>
          </div>
        </section>
        <aside className="stack" style={{ position: "sticky", top: 20 }}>
          <section className="card">
            <h3 className="card-title"><Wand2 size={16} />{t("write.actions")}</h3>
            <div className="chips">
              {ACTIONS.map((name) => (
                <button key={name} className={`chip ${action === name ? "on" : ""}`} disabled={busy} onClick={() => name === "custom" || name === "translate" ? setAction(name) : run(name)}>{t(`write.a.${name}`)}</button>
              ))}
            </div>
            {action === "custom" && (
              <div className="stack" style={{ marginTop: 12 }}>
                <textarea className="textarea" rows={3} placeholder={t("write.custom_placeholder")} value={instruction} onChange={(e) => setInstruction(e.target.value)} />
                <button className="btn primary" disabled={busy || !instruction.trim()} onClick={() => run("custom")}><Sparkles size={15} />{t("write.run")}</button>
              </div>
            )}
            {action === "translate" && (
              <div className="row nowrap" style={{ marginTop: 12 }}>
                <select className="select" value={target} onChange={(e) => setTarget(e.target.value)}>
                  {BRIDGE_LANGUAGES.map((code) => <option key={code} value={code}>{languageName(code, lang)}</option>)}
                </select>
                <button className="btn primary" disabled={busy} onClick={() => run("translate")}>{t("write.run")}</button>
              </div>
            )}
          </section>
          {(busy || result) && (
            <section className="card">
              <h3 className="card-title">{busy ? <Loader2 size={16} className="spin" /> : <Check size={16} />}{t(`write.a.${action}`)}<span className="spacer" />
                {busy && <button className="btn sm" onClick={() => abort.current?.abort()}><Square size={13} /></button>}
              </h3>
              <div style={{ maxHeight: "48vh", overflow: "auto" }}><Markdown text={result || "…"} /></div>
              {!busy && result && (
                <div className="row" style={{ marginTop: 12 }}>
                  <button className="btn primary sm" onClick={apply}><Replace size={14} />{action === "continue" ? t("write.append") : t("write.replace")}</button>
                  <button className="btn sm" onClick={() => navigator.clipboard.writeText(result).then(() => toast(t("common.copied")))}><Copy size={14} />{t("common.copy")}</button>
                  <button className="btn ghost sm" onClick={() => setResult("")}>{t("common.discard")}</button>
                </div>
              )}
            </section>
          )}
        </aside>
      </div>
    </div>
  );
}
