import { Bot, ExternalLink, Globe, Loader2, Monitor, Power, ShieldCheck } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { Callout } from "../components/ui";
import { useStore } from "../store";

interface Tab { title: string; url: string; agent: boolean }
interface BrowserState { available: boolean; open: boolean; tabs: Tab[] }

export const AGENT_TASK_KEY = "kanga.agentTask";

export default function BrowserPage() {
  const { t, fail, go } = useStore();
  const [state, setState] = useState<BrowserState | null>(null);
  const [url, setUrl] = useState("");
  const [task, setTask] = useState("");
  const [busy, setBusy] = useState(false);
  const [shot, setShot] = useState("");

  const load = useCallback(() => api.get<BrowserState>("/api/browser").then(setState).catch(() => {}), []);
  useEffect(() => { load(); const id = setInterval(load, 3000); return () => clearInterval(id); }, [load]);
  useEffect(() => {
    if (!state?.open) { setShot(""); return; }
    const tick = () => setShot(`/api/browser/screenshot?t=${Date.now()}`);
    tick();
    const id = setInterval(tick, 2500);
    return () => clearInterval(id);
  }, [state?.open]);

  const open = async (target?: string) => {
    setBusy(true);
    try { await api.post("/api/browser/open", target ? { url: target } : {}); await load(); } catch (e) { fail(e); } finally { setBusy(false); }
  };
  const close = async () => { try { await api.post("/api/browser/close"); await load(); } catch (e) { fail(e); } };
  const runTask = async () => {
    const content = task.trim();
    if (!content) return;
    try {
      const chat = await api.post<{ id: string }>("/api/chats", { persona: "assistant" });
      try { sessionStorage.setItem(AGENT_TASK_KEY, JSON.stringify({ chat: chat.id, content })); } catch { /* ignore */ }
      go("chat", chat.id);
    } catch (e) { fail(e); }
  };

  return (
    <div className="page-inner">
      <div className="head">
        <div><h1>{t("browser.title")}</h1><p>{t("browser.subtitle")}</p></div>
        <div className="row">
          {state?.open ? (
            <button className="btn danger" onClick={close}><Power size={15} />{t("browser.close")}</button>
          ) : (
            <button className="btn primary" disabled={busy || !state?.available} onClick={() => open()}>
              {busy ? <Loader2 size={15} className="spin" /> : <Globe size={15} />}{t("browser.open")}
            </button>
          )}
        </div>
      </div>
      {state && !state.available && <Callout kind="warn">{t("error.browser.missing")}</Callout>}
      <div className="split">
        <div>
          <section className="card stack">
            <h3 className="card-title"><Bot size={16} />{t("browser.agent")}</h3>
            <p className="muted" style={{ margin: 0 }}>{t("browser.agent_hint")}</p>
            <textarea rows={3} placeholder={t("browser.task_placeholder")} value={task} onChange={(e) => setTask(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); runTask(); } }} />
            <div className="chips">
              {["browser.ex1", "browser.ex2", "browser.ex3"].map((k) => <button key={k} className="chip" onClick={() => setTask(t(k))}>{t(k)}</button>)}
            </div>
            <div className="row"><button className="btn primary" disabled={!task.trim()} onClick={runTask}><Bot size={15} />{t("browser.run")}</button></div>
          </section>
          <section className="card stack">
            <h3 className="card-title"><Globe size={16} />{t("browser.go")}</h3>
            <div className="row">
              <input style={{ flex: 1 }} placeholder="https://" value={url} onChange={(e) => setUrl(e.target.value)}
                onKeyDown={(e) => { if (e.key === "Enter" && url.trim()) open(url.trim()); }} />
              <button className="btn" disabled={!url.trim() || !state?.available} onClick={() => open(url.trim())}><ExternalLink size={15} /></button>
            </div>
            {state?.tabs.length ? (
              <div className="stack" style={{ gap: 4 }}>
                <span className="faint">{t("browser.tabs", { n: state.tabs.length })}</span>
                {state.tabs.map((tab, i) => (
                  <div key={i} className="row" style={{ gap: 8 }}>
                    {tab.agent ? <span className="tag ok">AI</span> : <span className="tag">{i + 1}</span>}
                    <span className="ellipsis" style={{ maxWidth: 380 }} title={tab.url}>{tab.title || tab.url}</span>
                  </div>
                ))}
              </div>
            ) : null}
          </section>
          <Callout><ShieldCheck size={14} style={{ verticalAlign: -2 }} /> {t("browser.safety")}</Callout>
        </div>
        <div>
          <section className="card stack">
            <h3 className="card-title"><Monitor size={16} />{t("browser.preview")}</h3>
            {shot ? <img src={shot} alt="" style={{ width: "100%", borderRadius: 10 }} onError={() => setShot("")} />
              : <p className="faint" style={{ margin: 0 }}>{t("browser.preview_empty")}</p>}
          </section>
        </div>
      </div>
    </div>
  );
}
