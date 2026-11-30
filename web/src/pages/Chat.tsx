import {
  ArrowUp, Bookmark, Bot, SlidersHorizontal, Check, Copy, Download, FileText, Image as ImageIcon, Languages, Loader2, Lock, MessageSquarePlus, Mic, Paperclip,
  Pin, RefreshCw, Search, Square, Trash2, Volume2, X,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, ApiError, fileToDataUrl } from "../api";
import type { AgentForm, AgentStep, Chat, Message, StreamEvent } from "../api";
import { Recorder } from "../audio";
import { Markdown } from "../components/Markdown";
import { BridgeToggle, Empty, Modal, Progress } from "../components/ui";
import { BrainChip } from "../components/brain";
import { KeyField } from "../components/engines";
import { take } from "../components/palette";
import { useStore } from "../store";
import { AGENT_TASK_KEY } from "./Browser";

interface Attachment { name: string; text?: string; image?: string; chars?: number }
interface Persona { id: string; name: string; prompt: string; custom?: boolean }

const SUGGESTIONS = ["chat.s1", "chat.s2", "chat.s3", "chat.s4"];
const IMAGE_EXT = /\.(png|jpe?g|webp|gif|bmp)$/i;

export default function ChatPage() {
  const { t, fail, toast, prefs, save, live, status, go, sub, page } = useStore();
  const [chats, setChats] = useState<Chat[]>([]);
  const [current, setCurrent] = useState<Chat | null>(null);
  const [personas, setPersonas] = useState<Persona[]>([]);
  const [input, setInput] = useState("");
  const [attachments, setAttachments] = useState<Attachment[]>([]);
  const [busy, setBusy] = useState(false);
  const [phase, setPhase] = useState("");
  const [draft, setDraft] = useState("");
  const [modelDraft, setModelDraft] = useState("");
  const [filter, setFilter] = useState("");
  const [recording, setRecording] = useState(false);
  const [level, setLevel] = useState(0);
  const [showOriginal, setShowOriginal] = useState<Record<string, boolean>>({});
  const [speaking, setSpeaking] = useState("");
  const abort = useRef<AbortController | null>(null);
  const recorder = useRef<Recorder | null>(null);
  const bottom = useRef<HTMLDivElement | null>(null);
  const fileInput = useRef<HTMLInputElement | null>(null);
  const audio = useRef<HTMLAudioElement | null>(null);
  const llm = live.llm ?? status?.llm;
  const bridge = prefs?.translate_chat ?? false;
  const [voiceMode, setVoiceMode] = useState(() => { try { return localStorage.getItem("kanga.voiceMode") === "1"; } catch { return false; } });
  const voiceModeRef = useRef(voiceMode);
  const [agentMode, setAgentMode] = useState(() => { try { return localStorage.getItem("kanga.agent") === "1"; } catch { return false; } });
  useEffect(() => { try { localStorage.setItem("kanga.agent", agentMode ? "1" : "0"); } catch { /* ignore */ } }, [agentMode]);
  const [liveSteps, setLiveSteps] = useState<AgentStep[]>([]);
  const [agentProgress, setAgentProgress] = useState<StreamEvent["progress"] | null>(null);
  const [toolsOpen, setToolsOpen] = useState(false);
  const [disabledTools, setDisabledTools] = useState<string[]>(() => { try { return JSON.parse(localStorage.getItem("kanga.agentOff") || "[]"); } catch { return []; } });
  useEffect(() => { try { localStorage.setItem("kanga.agentOff", JSON.stringify(disabledTools)); } catch { /* ignore */ } }, [disabledTools]);
  useEffect(() => { voiceModeRef.current = voiceMode; try { localStorage.setItem("kanga.voiceMode", voiceMode ? "1" : "0"); } catch { /* ignore */ } }, [voiceMode]);

  /** "/img a cat on the moon" - paint inside the conversation. */
  const paintInChat = async (chat: Chat, command: string, prompt: string) => {
    setInput(""); setBusy(true); setPhase("chat.painting"); setDraft("");
    setCurrent({ ...chat, messages: [...chat.messages, { id: `tmp-${Date.now()}`, role: "user", content: command, created: Date.now() / 1000 }] });
    try {
      await api.patch(`/api/chats/${chat.id}`, { append: { role: "user", content: command } });
      const cloudImages = prefs?.engines?.image.mode === "api";
      const packs = cloudImages ? [] : (await api.get<{ items: { id: string; installed: boolean }[] }>("/api/hub/image-packs")).items.filter((p) => p.installed);
      if (!cloudImages && !packs.length) { toast(t("chat.no_image_model"), "error"); return; }
      const job = await api.post<{ job_id: string; final_prompt: string }>("/api/image/generate", { prompt, pack: packs[0]?.id, translate: true });
      for (;;) {
        await new Promise((r) => setTimeout(r, 900));
        const s = await api.get<{ status: string; items?: string[]; error?: { message?: string } | null; preview?: string }>(`/api/image/jobs/${job.job_id}`);
        if (s.preview) setDraft(`![](${s.preview})`);
        if (s.status === "completed") {
          const alt = prompt.replace(/[[\]]/g, "");
          const images = (s.items || []).map((id) => `![${alt}](/api/gallery/${id}/file/image.png)`).join("\n");
          const body = `${images}\n\n*${job.final_prompt}*`;
          await api.patch(`/api/chats/${chat.id}`, { append: { role: "assistant", content: body } });
          break;
        }
        if (["failed", "cancelled", "missing"].includes(s.status)) { toast(`${t("image.failed")} ${s.error?.message || ""}`, "error"); break; }
      }
    } catch (e) { fail(e); } finally {
      setBusy(false); setPhase(""); setDraft(""); open(chat.id); loadList();
    }
  };

  const loadList = useCallback(async () => {
    try { setChats((await api.get<{ items: Chat[] }>("/api/chats")).items); } catch (e) { fail(e); }
  }, [fail]);

  const open = useCallback(async (id: string) => {
    try { setCurrent(await api.get<Chat>(`/api/chats/${id}`)); } catch (e) { fail(e); }
  }, [fail]);

  useEffect(() => {
    loadList();
    api.get<{ items: Persona[] }>("/api/personas").then((r) => setPersonas(r.items)).catch(() => {});
  }, [loadList, status?.vault.unlocked]);

  const handledSub = useRef("");
  useEffect(() => {
    if (page !== "chat" || !sub || handledSub.current === sub) return;  // #/chat/<id> only, once per id
    let task: { chat: string; content: string } | null = null;
    try { task = JSON.parse(sessionStorage.getItem(AGENT_TASK_KEY) || "null"); } catch { task = null; }
    if (task && task.chat === sub && busy) return;  // another answer is streaming: start this task right after it
    handledSub.current = sub;
    if (task && task.chat === sub) {
      try { sessionStorage.removeItem(AGENT_TASK_KEY); } catch { /* ignore */ }
      api.get<Chat>(`/api/chats/${sub}`).then((c) => { setCurrent(c); setAgentMode(true); send(false, task!.content, true, c); }).catch(fail);
      return;
    }
    open(sub);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sub, open, page, busy]);
  useEffect(() => { bottom.current?.scrollIntoView({ block: "end" }); }, [current?.messages.length, draft]);

  useEffect(() => {  // Ctrl+K > New chat (also when the page was not open yet)
    const onNew = () => { if (take("new-chat")) newChat(); };
    onNew();
    window.addEventListener("kanga:new-chat", onNew);
    return () => window.removeEventListener("kanga:new-chat", onNew);
  });
  const newChat = async (persona = current?.persona || "assistant") => {
    try {
      const chat = await api.post<Chat>("/api/chats", { persona });
      setCurrent(chat);
      loadList();
      return chat;
    } catch (e) { fail(e); return null; }
  };

  const streaming = useRef("");  // the chat an answer is streaming into
  const currentRef = useRef(current);
  currentRef.current = current;
  const handleEvent = (event: StreamEvent, chatId: string) => {
    switch (event.type) {
      case "status": setPhase(event.key || ""); break;
      case "translated_in": setPhase("chat.thinking"); break;
      case "delta": setDraft((d) => d + (event.text || "")); break;
      case "agent_step": if (event.step) setLiveSteps((s) => [...s, event.step!]); setAgentProgress(null); setPhase("chat.agent_working"); break;
      case "agent_progress": setAgentProgress(event.progress ?? null); break;
      case "agent_result": setLiveSteps((s) => s.map((x, i) => (i === s.length - 1 ? { ...x, ok: !/^(Unknown tool|Bad arguments|The browser is not|Refused)/.test(event.result?.preview || "") } : x))); break;
      case "model_delta": setModelDraft((d) => d + (event.text || "")); break;
      case "final":
        setCurrent((c) => (c && c.id === chatId ? { ...c, title: event.title || c.title, messages: [...c.messages, event.message!] } : c));
        if (voiceModeRef.current && event.message) speak(event.message);
        setDraft("");
        setModelDraft("");
        break;
      case "error": toast(t(event.key || "error.generic") + (event.detail ? ` — ${event.detail}` : ""), "error"); break;
      default: break;
    }
  };

  const send = async (regenerate = false, override?: string, forceAgent?: boolean, target?: Chat) => {
    const content = (override ?? input).trim();
    if (busy || (!content && !regenerate && !attachments.length)) return;
    let chat = target ?? current;
    if (!chat) chat = await newChat();
    if (!chat) return;
    const imageCommand = !regenerate && content.match(/^\/(img|image|resim|çiz|ciz)\s+(.+)/is);
    if (imageCommand) return paintInChat(chat, content, imageCommand[2]);
    const chatId = chat.id;
    if (!regenerate) {
      const optimistic: Message = { id: `tmp-${Date.now()}`, role: "user", content, created: Date.now() / 1000,
        images: attachments.filter((a) => a.image).map((a) => a.image!), attachments: attachments.filter((a) => a.text).map((a) => ({ name: a.name, chars: a.chars || 0 })) };
      setCurrent({ ...chat, messages: [...chat.messages, optimistic] });
    } else {
      setCurrent({ ...chat, messages: chat.messages.slice(0, chat.messages.map((m) => m.role).lastIndexOf("user") + 1) });
    }
    const sending = regenerate ? [] : attachments;
    if (!regenerate) { setInput(""); setAttachments([]); }  // Regenerate / Retry keep what is being typed
    streaming.current = chatId;
    setBusy(true); setDraft(""); setModelDraft(""); setLiveSteps([]); setPhase("chat.thinking");
    abort.current = new AbortController();
    try {
      await api.stream(`/api/chats/${chatId}/send`, { content, attachments: sending, translate: bridge, regenerate,
          options: (forceAgent ?? agentMode) ? { agent: true, ...(disabledTools.length ? { tools: AGENT_TOOLS.filter((x) => !disabledTools.includes(x)) } : {}) } : undefined },
        (e) => handleEvent(e, chatId), abort.current.signal);
    } catch (e) {
      if (!(e instanceof DOMException && e.name === "AbortError")) fail(e);
    } finally {
      setBusy(false); setPhase(""); setDraft(""); setModelDraft(""); setLiveSteps([]); setAgentProgress(null); abort.current = null;
      streaming.current = "";
      if (currentRef.current?.id === chatId) open(chatId);  // do not pull the user back from another chat
      loadList();
    }
  };

  const addFiles = async (files: FileList | File[] | null) => {
    for (const file of Array.from(files || [])) {
      try {
        if (IMAGE_EXT.test(file.name) || file.type.startsWith("image/")) {
          setAttachments((a) => [...a, { name: file.name, image: "" }]);
          const url = await fileToDataUrl(file);
          setAttachments((a) => a.map((x) => (x.name === file.name && x.image === "" ? { ...x, image: url } : x)));
        } else {
          const result = await api.raw<{ text: string; chars: number; tokens: number }>(`/api/documents/extract?name=${encodeURIComponent(file.name)}`, file);
          setAttachments((a) => [...a, { name: file.name, text: result.text, chars: result.chars }]);
          if (llm?.plan && result.tokens > llm.plan.ctx * 0.8) toast(t("chat.doc_too_long", { tokens: result.tokens, ctx: llm.plan.ctx }), "info");
        }
      } catch (e) { fail(e); }
    }
  };

  const toggleMic = async () => {
    if (recording && recorder.current) {
      setRecording(false);
      try {
        const wav = await recorder.current.stop();
        setPhase("chat.transcribing");
        const result = await api.raw<{ text: string }>(`/api/voice/stt?lang=${prefs?.user_language || ""}`, wav);
        if (voiceModeRef.current && result.text.trim()) { setPhase(""); send(false, result.text); return; }
        setInput((v) => (v ? `${v} ${result.text}` : result.text));
      } catch (e) { fail(e); } finally { setPhase(""); }
      return;
    }
    try {
      recorder.current = new Recorder();
      await recorder.current.start(setLevel);
      setRecording(true);
    } catch (e) {
      if (e instanceof ApiError) fail(e); else toast(t("voice.mic_denied"), "error");
    }
  };

  const speak = async (message: Message) => {
    if (speaking === message.id) { audio.current?.pause(); setSpeaking(""); return; }
    try {
      setSpeaking(message.id);
      const blob = await api.blob("/api/voice/tts", { text: message.content.replace(/```[\s\S]*?```/g, "").slice(0, 6000) });
      audio.current?.pause();
      audio.current = new Audio(URL.createObjectURL(blob));
      audio.current.onended = () => setSpeaking("");
      await audio.current.play();
    } catch (e) { setSpeaking(""); fail(e); }
  };

  const saveToGallery = (message: Message) =>
    api.post("/api/gallery", { text: message.content, title: current?.title }).then(() => toast(t("chat.saved"))).catch(fail);

  const update = async (changes: Partial<Chat>) => {
    if (!current) return;
    try { setCurrent(await api.patch<Chat>(`/api/chats/${current.id}`, changes)); loadList(); } catch (e) { fail(e); }
  };

  const remove = async (id: string) => {
    if (!confirm(t("chat.confirm_delete"))) return;
    await api.del(`/api/chats/${id}`).catch(fail);
    if (current?.id === id) setCurrent(null);
    loadList();
  };

  const visible = useMemo(() => chats.filter((c) => !filter || (c.title || "").toLowerCase().includes(filter.toLowerCase())), [chats, filter]);
  const lastAssistant = current?.messages.map((m) => m.role).lastIndexOf("assistant") ?? -1;
  const chatEngine = prefs?.engines?.chat;
  const noBrain = chatEngine?.mode === "local" && (status?.models ?? 0) === 0;

  return (
    <div className="chat">
      <aside className="chat-list">
        <div className="chat-list-head">
          <button className="btn primary grow" onClick={() => newChat()}><MessageSquarePlus size={16} />{t("chat.new")}</button>
        </div>
        <div style={{ padding: "0 14px 10px" }}>
          <div className="row nowrap" style={{ position: "relative" }}>
            <Search size={14} style={{ position: "absolute", left: 10, color: "var(--text-3)" }} />
            <input className="input" style={{ paddingLeft: 30, height: 34 }} placeholder={t("chat.search")} value={filter} onChange={(e) => setFilter(e.target.value)} />
          </div>
        </div>
        <div className="chat-list-items">
          {visible.map((c) => (
            <div key={c.id} className={`chat-item ${current?.id === c.id ? "on" : ""}`} onClick={() => !c.locked && open(c.id)}>
              {c.locked ? <Lock size={13} /> : c.pinned ? <Pin size={13} /> : null}
              <span className="ellipsis grow">{c.locked ? t("vault.locked_item") : c.title || t("chat.untitled")}</span>
              {!c.locked && <button className="btn ghost sm icon" onClick={(e) => { e.stopPropagation(); remove(c.id); }}><Trash2 size={13} /></button>}
            </div>
          ))}
          {!visible.length && <p className="faint" style={{ padding: 12 }}>{t("chat.empty_list")}</p>}
        </div>
      </aside>

      <section className="chat-main">
        <div className="chat-top">
          <b className="ellipsis" style={{ maxWidth: 320 }}>{current?.title || t("chat.new")}</b>
          <select className="select" style={{ width: 180, height: 32, padding: "4px 30px 4px 10px" }} value={current?.persona || "assistant"}
            onChange={(e) => current ? update({ persona: e.target.value }) : newChat(e.target.value)}>
            {personas.map((p) => <option key={p.id} value={p.id}>{p.custom ? p.name : t(p.name)}</option>)}
          </select>
          <span className="grow" />
          <button className={`chip ${voiceMode ? "on" : ""}`} onClick={() => setVoiceMode(!voiceMode)} title={t("chat.voice_mode_hint")}>
            <Volume2 size={13} />{t("chat.voice_mode")}
          </button>
          <BridgeToggle value={bridge} onChange={(v) => save({ translate_chat: v })} />
          <BrainChip />
          {current && (
            <>
              <button className="btn ghost sm icon" title={t("chat.pin")} onClick={() => update({ pinned: !current.pinned })}><Pin size={15} /></button>
              <a className="btn ghost sm icon" title={t("chat.export")} href={`/api/chats/${current.id}/export?fmt=md`}><Download size={15} /></a>
            </>
          )}
        </div>

        <div className="messages">
          <div className="messages-inner">
            {noBrain && (
              <div className="callout accent">
                <span className="grow">{t("chat.no_model")}</span>
                <BrainChip />
                <button className="btn sm primary" onClick={() => go("models")}>{t("chat.get_model")}</button>
              </div>
            )}
            {!current?.messages.length && !busy && (
              <Empty icon={<img src="/icon.svg" width={56} height={56} alt="" />} title={t("chat.hello")}>
                <p>{t("chat.hello_text")}</p>
                <div className="chips" style={{ justifyContent: "center", marginTop: 12 }}>
                  {SUGGESTIONS.map((key) => <button key={key} className="chip" onClick={() => setInput(t(key))}>{t(key)}</button>)}
                </div>
              </Empty>
            )}
            {current?.messages.map((m, index) => (
              <div key={m.id} className={`msg ${m.role}`}>
                <div className="avatar">{m.role === "user" ? (prefs?.user_language || "U").toUpperCase().slice(0, 2) : "K"}</div>
                <div className="body">
                  {m.role === "user" ? (
                    <>
                      {(m.images?.length || m.attachments?.length) ? (
                        <div className="row" style={{ marginBottom: 6 }}>
                          {m.images?.map((src, i) => <img key={i} src={src} alt="" style={{ width: 120, borderRadius: 10 }} />)}
                          {m.attachments?.map((a) => <span key={a.name} className="attach"><FileText size={13} />{a.name}</span>)}
                        </div>
                      ) : null}
                      <div className="bubble">{m.content}</div>
                    </>
                  ) : (
                    <>
                      {m.steps?.length ? <StepList steps={m.steps} t={t} /> : null}
                      <Markdown text={showOriginal[m.id] && m.model_content ? m.model_content : m.content} />
                      {m.form && index === lastAssistant && index === (current?.messages.length ?? 0) - 1 && !busy &&
                        <FormCard form={m.form} t={t} onSubmit={(text) => send(false, text, true)} />}
                    </>
                  )}
                  <div className="meta">
                    {m.role === "assistant" && m.tps ? <span>{m.tps} tok/s</span> : null}
                    {m.role === "assistant" && m.seconds ? <span>{m.seconds}s</span> : null}
                    {m.model_content && <button className="btn ghost sm" style={{ height: 22 }} onClick={() => setShowOriginal((s) => ({ ...s, [m.id]: !s[m.id] }))}><Languages size={12} />{showOriginal[m.id] ? t("chat.show_translated") : t("chat.show_original")}</button>}
                  </div>
                  <div className="msg-actions">
                    <CopyButton text={m.content} />
                    {m.role === "assistant" && (
                      <>
                        <button className="btn ghost sm icon" title={t("chat.read_aloud")} onClick={() => speak(m)}>{speaking === m.id ? <Square size={13} /> : <Volume2 size={14} />}</button>
                        <button className="btn ghost sm icon" title={t("chat.save")} onClick={() => saveToGallery(m)}><Bookmark size={14} /></button>
                        {index === lastAssistant && !busy && <button className="btn ghost sm icon" title={t("chat.regenerate")} onClick={() => send(true)}><RefreshCw size={14} /></button>}
                      </>
                    )}
                  </div>
                </div>
              </div>
            ))}
            {!busy && current?.messages.length && current.messages[current.messages.length - 1].role === "user" ? (
              <div className="row" style={{ justifyContent: "center" }}>
                <button className="btn sm" onClick={() => send(true)}><RefreshCw size={14} />{t("chat.retry")}</button>
              </div>
            ) : null}
            {busy && current?.id === streaming.current && (
              <div className="msg assistant">
                <div className="avatar">K</div>
                <div className="body">
                  {liveSteps.length > 0 && <StepList steps={liveSteps} t={t} live />}
                  {agentProgress && (
                    <div className="agent-progress">
                      <span>{t(`video.stage.${agentProgress.stage}`)} · {Math.round(agentProgress.percent || 0)}% <span className="faint">{agentProgress.detail}</span></span>
                      <Progress value={agentProgress.percent || 0} />
                    </div>
                  )}
                  {draft && <Markdown text={draft} />}
                  {(!draft || phase === "chat.translating_out") && (
                    <div className="thinking" style={{ marginTop: draft ? 8 : 0 }}><Loader2 size={14} className="spin" />{t(phase || "chat.thinking")}{llm?.loading ? ` · ${t("brain.loading")}` : ""}</div>
                  )}
                  {modelDraft && !draft && <div className="original"><Markdown text={modelDraft} /></div>}
                </div>
              </div>
            )}
            <div ref={bottom} />
          </div>
        </div>

        <div className="composer-wrap">
          <div className="composer" onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); addFiles(e.dataTransfer.files); }}>
            {attachments.length > 0 && (
              <div className="row" style={{ padding: "2px 4px 8px" }}>
                {attachments.map((a, i) => (
                  <span key={i} className="attach">
                    {a.image ? <img src={a.image} alt="" /> : a.image === "" ? <Loader2 size={13} className="spin" /> : <FileText size={13} />}
                    <span className="ellipsis" style={{ maxWidth: 160 }}>{a.name}</span>
                    {a.chars ? <span className="faint">{Math.round(a.chars / 4).toLocaleString()} tok</span> : null}
                    <X size={13} style={{ cursor: "pointer" }} onClick={() => setAttachments((all) => all.filter((_, j) => j !== i))} />
                  </span>
                ))}
              </div>
            )}
            <textarea rows={Math.min(8, Math.max(1, input.split("\n").length))} placeholder={recording ? t("chat.listening") : t("chat.placeholder")} value={input}
              onChange={(e) => setInput(e.target.value)}
              onPaste={(e) => { const files = Array.from(e.clipboardData.files); if (files.length) { e.preventDefault(); addFiles(files); } }}
              onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); } }} />
            <div className="row between">
              <div className="row" style={{ gap: 2 }}>
                <button className="btn ghost sm icon" title={t("chat.attach")} onClick={() => fileInput.current?.click()}><Paperclip size={16} /></button>
                <button className="btn ghost sm icon" title={t("chat.attach_image")} onClick={() => { if (fileInput.current) { fileInput.current.accept = "image/*"; fileInput.current.click(); fileInput.current.accept = ""; } }}><ImageIcon size={16} /></button>
                <button className={`btn sm icon ${recording ? "primary" : "ghost"}`} title={t("chat.dictate")} onClick={toggleMic}
                  style={recording ? { boxShadow: `0 0 0 ${2 + level * 10}px rgba(139,124,255,.35)` } : undefined}><Mic size={16} /></button>
                <button className={`btn sm ${agentMode ? "primary" : "ghost"}`} title={t("chat.agent_hint")} onClick={() => setAgentMode((v) => !v)}><Bot size={15} />{t("chat.agent")}</button>
                {agentMode && <button className="btn ghost sm icon" title={t("agent.tools")} onClick={() => setToolsOpen(true)}><SlidersHorizontal size={14} />{disabledTools.length ? <span className="badge">{AGENT_TOOLS.length - disabledTools.length}</span> : null}</button>}
                <input ref={fileInput} type="file" multiple hidden onChange={(e) => { addFiles(e.target.files); e.target.value = ""; }} />
              </div>
              {busy ? (
                <button className="btn sm" onClick={() => abort.current?.abort()}><Square size={14} />{t("chat.stop")}</button>
              ) : (
                <button className="btn primary sm icon" disabled={!input.trim() && !attachments.length} onClick={() => send()}><ArrowUp size={17} /></button>
              )}
            </div>
          </div>
          <p className="faint" style={{ textAlign: "center", margin: "8px 0 0" }}>{t("chat.privacy")}</p>
        </div>
        {toolsOpen && (
          <Modal title={t("agent.tools")} onClose={() => setToolsOpen(false)} width={560}>
            <p className="muted" style={{ marginTop: 0 }}>{t("agent.tools_hint")}</p>
            <div className="grid-2">
              {AGENT_TOOLS.map((tool) => (
                <label key={tool} className="row nowrap" style={{ gap: 8, cursor: "pointer" }}>
                  <input type="checkbox" checked={!disabledTools.includes(tool)}
                    onChange={(e) => setDisabledTools((d) => (e.target.checked ? d.filter((x) => x !== tool) : [...d, tool]))} />
                  <span>{TOOL_ICON[tool]} {t(toolKey(tool))}</span>
                </label>
              ))}
            </div>
            <div className="row" style={{ marginTop: 14 }}><button className="btn sm" onClick={() => setDisabledTools([])}>{t("agent.all_tools")}</button></div>
            <div className="stack" style={{ gap: 6, marginTop: 16 }}>
              <span className="label">{t("engines.search")}</span>
              <span className="faint">{t("engines.search_text")}</span>
              <KeyField name="brave_key" label="Brave Search API" link="https://api-dashboard.search.brave.com/app/keys" />
            </div>
          </Modal>
        )}
      </section>
    </div>
  );
}

const AGENT_TOOLS = ["research", "read_url", "browser", "weather", "generate_image", "make_video", "speak", "save_note",
  "search_gallery", "system_info", "calculator", "current_time", "ask_user"];
/** Translation key for a tool (or a browser action) in the step list and the tools dialog. */
const TOOL_KEY: Record<string, string> = { research: "agent.tool.web_search", read_url: "agent.tool.open_page", browser: "nav.browser",
  open: "agent.tool.open_page", read: "agent.tool.read_page", click: "agent.tool.click", type: "agent.tool.type_text", back: "agent.tool.go_back" };
const toolKey = (tool: string, action?: string) => (action && TOOL_KEY[action]) || TOOL_KEY[tool] || `agent.tool.${tool}`;

/** Multiple-choice questions the agent asks when a request is missing details. */
function FormCard({ form, t, onSubmit }: { form: AgentForm; t: (key: string, vars?: Record<string, string | number>) => string; onSubmit: (text: string) => void }) {
  const auto = t("agent.decide");
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [other, setOther] = useState<Record<string, string>>({});
  const submit = (all?: boolean) => {
    const lines = form.questions.map((q) => `- ${q.question} → ${all ? auto : (other[q.id]?.trim() || answers[q.id] || auto)}`);
    onSubmit(`${t("agent.answers")}\n${lines.join("\n")}`);
  };
  return (
    <div className="agent-form">
      {form.questions.map((q) => (
        <div key={q.id} className="q">
          <b>{q.question}</b>
          <div className="chips">
            {[...q.options, auto].map((o) => (
              <button key={o} className={`chip ${answers[q.id] === o && !other[q.id] ? "on" : ""}`} onClick={() => { setAnswers({ ...answers, [q.id]: o }); setOther({ ...other, [q.id]: "" }); }}>{o}</button>
            ))}
          </div>
          <input className="input" placeholder={t("agent.other")} value={other[q.id] || ""} onChange={(e) => setOther({ ...other, [q.id]: e.target.value })} />
        </div>
      ))}
      <div className="row">
        <button className="btn primary sm" onClick={() => submit()}><ArrowUp size={14} />{t("agent.send_answers")}</button>
        <button className="btn ghost sm" onClick={() => submit(true)}>{t("agent.decide_all")}</button>
      </div>
    </div>
  );
}

const TOOL_ICON: Record<string, string> = { research: "🔎", read_url: "🌐", browser: "🧭", open: "🌐", read: "📄", type: "⌨️", back: "↩️", web_search: "🔎", open_page: "🌐", read_page: "📄", click: "👆", type_text: "⌨️",
  go_back: "↩️", generate_image: "🎨", save_note: "📝", calculator: "🧮", weather: "🌤️", make_video: "🎬", ask_user: "❓", speak: "🔊", search_gallery: "🗂️", system_info: "💻", current_time: "🕒" };

function StepList({ steps, t, live }: { steps: AgentStep[]; t: (key: string, vars?: Record<string, string | number>) => string; live?: boolean }) {
  return (
    <div className="agent-steps">
      {steps.map((s, i) => (
        <div key={i} className={`agent-step ${s.ok === false ? "bad" : ""}`}>
          <span>{TOOL_ICON[s.action || s.tool] || TOOL_ICON[s.tool] || "🔧"}</span>
          <b>{t(toolKey(s.tool, s.action))}</b>
          <span className="ellipsis faint">{s.detail}</span>
          {live && i === steps.length - 1 && s.ok === undefined && <Loader2 size={12} className="spin" />}
        </div>
      ))}
    </div>
  );
}

function CopyButton({ text }: { text: string }) {
  const [done, setDone] = useState(false);
  return (
    <button className="btn ghost sm icon" onClick={() => navigator.clipboard.writeText(text).then(() => { setDone(true); setTimeout(() => setDone(false), 1400); })}>
      {done ? <Check size={14} /> : <Copy size={14} />}
    </button>
  );
}
