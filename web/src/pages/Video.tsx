import {
  ArrowDown, ArrowUp, Clapperboard, Download, Film, Images, Loader2, Music, Play, Plus, RefreshCw, Sparkles, Square,
  Subtitles, Trash2, Type, Volume2, Wand2, X, Youtube,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { CSSProperties } from "react";
import { api, ApiError } from "../api";
import { EnginePicker, KeyField, useKeys } from "../components/engines";
import { LocalChat, LocalImage } from "../components/localChoices";
import { Callout, Field, Modal, Progress, Switch } from "../components/ui";
import { BRIDGE_LANGUAGES, languageName } from "../i18n";
import { celebrate, take } from "../components/palette";
import { useStore } from "../store";

interface Media { gallery?: string; cache?: string; kind?: string; source?: string; credit?: string; term?: string }
interface Scene { text: string; prompt: string; media: Media[]; duration?: number; chapter?: string }
interface Options {
  style: string; minutes: number;
  subject: string; script: string; terms: string[]; language: string; paragraphs: number; aspect: string; source: string;
  concat: string; transition: string; clip_max: number; count: number; ai_style: string; voice: string; voice_rate: number;
  voice_volume: number; music: string; music_file: string; music_volume: number; subtitles: boolean; font: string;
  position: string; position_custom: number; color: string; size: number; stroke_color: string; stroke_width: number;
  gallery_items: string[]; scenes: Scene[];
}
interface Info {
  available: boolean; styles?: string[]; aspects: string[]; sources: string[]; concat: string[]; transitions: string[]; positions: string[];
  fonts: string[]; voices: string[]; tts_engine: string; image_ready: boolean; pexels: boolean; pixabay: boolean; music: string[];
  defaults: Options; saved: Partial<Options>;
}
interface Job { id: string; status: string; percent: number; created?: number; stage: string; detail?: string; items?: string[]; error?: string; script?: string; terms?: string[] }
/** "· ≈ 3:20" - remaining time from the progress so far (once there is enough of it to be meaningful). */
function eta(job: Job): string {
  const started = Number(job.created) || 0;
  const elapsed = Date.now() / 1000 - started;
  if (!started || job.percent < 8 || elapsed < 15) return "";
  const left = Math.max(0, Math.round(elapsed * (100 - job.percent) / job.percent));
  return ` · ≈ ${Math.floor(left / 60)}:${String(left % 60).padStart(2, "0")}`;
}

interface GalleryItem { id: string; kind: string; title?: string; files?: string[]; locked?: boolean }

const FONT_CSS: Record<string, string> = { Poppins: "KangaPoppins", "Poppins ExtraBold": "KangaPoppinsXB", Anton: "KangaAnton", "Bebas Neue": "KangaBebas" };
const ASPECT_RATIO: Record<string, string> = { "9:16": "9 / 16", "16:9": "16 / 9", "1:1": "1 / 1" };

function thumbOf(item: GalleryItem): string {
  const file = item.files?.find((f) => /^(thumb\.jpg|image\.(png|jpg))$/.test(f));
  return file ? `/api/gallery/${item.id}/file/${file}` : "";
}

export default function VideoPage() {
  const { t, fail, toast, go, sub, lang, prefs, live, page, status } = useStore();
  const [info, setInfo] = useState<Info | null>(null);
  const [opts, setOpts] = useState<Options | null>(null);
  const [tab, setTab] = useState<"studio" | "scenes">("studio");
  const [busy, setBusy] = useState("");
  const [job, setJob] = useState<Job | null>(null);
  const [results, setResults] = useState<string[]>([]);
  const [gallery, setGallery] = useState<GalleryItem[]>([]);
  const [picker, setPicker] = useState<null | { scene?: number }>(null);
  const [audioItems, setAudioItems] = useState<GalleryItem[]>([]);
  const voiceAudio = useRef<HTMLAudioElement | null>(null);

  // the page stays open in the background: refresh voices / models / keys whenever it is shown again,
  // and right after a key is saved on this page
  const { keys } = useKeys();
  useEffect(() => {
    if (page !== "video" || !restored.current) return;
    api.get<Info>("/api/video/options").then(setInfo).catch(() => {});
  }, [page, keys, prefs?.engines]);

  // save the whole studio as you go: subject, script, keywords, scenes, every option
  useEffect(() => {
    if (!opts || !restored.current) return;
    const id = setTimeout(() => api.put("/api/drafts/video", { draft: { opts, results, tab } }).catch(() => {}), 700);
    return () => clearTimeout(id);
  }, [opts, results, tab]);

  const set = useCallback(<K extends keyof Options>(key: K, value: Options[K]) => setOpts((o) => (o ? { ...o, [key]: value } : o)), []);

  const restored = useRef(false);
  const loadedSub = useRef("");
  useEffect(() => {
    Promise.all([api.get<Info>("/api/video/options"),
      api.get<{ draft: { opts?: Partial<Options>; results?: string[]; tab?: "studio" | "scenes" } | null; locked?: boolean }>("/api/drafts/video")
        .catch((e) => ({ draft: null, locked: e instanceof ApiError && e.status === 423 }))])
      .then(([data, saved]) => {
        setInfo(data);
        const draft = restored.current ? null : saved.draft;
        if (!saved.locked) restored.current = true;  // locked vault: restore (and only then save) after unlocking
        const base = { ...data.defaults, ...data.saved, language: (data.saved.language as string) || prefs?.user_language || lang, scenes: [] } as Options;
        setOpts((current) => (draft?.opts ? { ...(current ?? base), ...draft.opts } as Options : current ?? base));
        if (draft?.results?.length) {  // only videos that are still in the gallery
          Promise.all(draft.results.map((id) => api.get(`/api/gallery/${id}`).then(() => id).catch(() => "")))
            .then((ids) => setResults((r) => (r.length ? r : ids.filter(Boolean))));
        }
        if (draft?.tab) setTab(draft.tab);
      }).catch(fail);
    api.get<{ items: GalleryItem[] }>("/api/gallery?kind=audio").then((r) => setAudioItems(r.items.filter((i) => !i.locked))).catch(() => {});
  }, [fail, lang, prefs?.user_language, status?.vault.unlocked]);

  // #/video/<gallery id>: reopen a finished video's project for editing
  useEffect(() => {
    if (page !== "video" || !sub || !info || loadedSub.current === sub) return;
    loadedSub.current = sub;
    api.get<{ options: Partial<Options>; scenes: Scene[] }>(`/api/video/project/${sub}`).then((project) => {
      setOpts((o) => ({ ...(o as Options), ...project.options, scenes: project.scenes.map((s) => ({ text: s.text, prompt: s.prompt || "", media: s.media || [], duration: s.duration })) }));
      setTab("scenes");
      setResults([sub]);
    }).catch(fail);
  }, [sub, info, fail, page]);

  // follow a running job (also one started from chat or before a reload)
  useEffect(() => {
    if (!job && live.video?.status === "running") setJob(live.video as Job);
  }, [live.video, job]);
  useEffect(() => {
    if (!job || job.status !== "running") return;
    const id = setInterval(async () => {
      try {
        const next = await api.get<Job>(`/api/video/jobs/${job.id}`);
        setJob(next);
        if (next.status === "completed") {
          setResults(next.items || []);
          toast(t("video.done"));
          celebrate(t("video.done"));
          if (next.script && opts && !opts.script) set("script", next.script);
          if (next.terms?.length && opts && !opts.terms.length) set("terms", next.terms);
        } else if (next.status === "failed") {
          toast(`${t("video.failed")} ${t(`error.${next.error?.split(":")[0]}`)}`, "error");
          if (next.script && opts && !opts.script) set("script", next.script); // keep the written script for the next try
        }
      } catch { /* keep polling */ }
    }, 1000);
    return () => clearInterval(id);
  }, [job, opts, set, t, toast]);

  const needsGallery = opts?.source === "gallery" || picker !== null;
  useEffect(() => {
    if (!needsGallery || gallery.length) return;
    Promise.all([api.get<{ items: GalleryItem[] }>("/api/gallery?kind=image"), api.get<{ items: GalleryItem[] }>("/api/gallery?kind=video")])
      .then(([a, b]) => setGallery([...a.items, ...b.items].filter((i) => !i.locked))).catch(fail);
  }, [needsGallery, gallery.length, fail]);

  const run = async (key: string, fn: () => Promise<void>) => {
    setBusy(key);
    try { await fn(); } catch (e) { fail(e); } finally { setBusy(""); }
  };

  const generateScript = () => run("script", async () => {
    if (!opts?.subject.trim()) { toast(t("video.need_subject"), "error"); return; }
    const r = await api.post<{ script: string }>("/api/video/script", { subject: opts.subject, language: opts.language, paragraphs: opts.paragraphs, style: opts.style, minutes: opts.minutes });
    setOpts((o) => (o ? { ...o, script: r.script, scenes: [] } : o));
    if (info?.pexels || info?.pixabay) {
      const k = await api.post<{ terms: string[] }>("/api/video/terms", { subject: opts.subject, script: r.script });
      set("terms", k.terms);
    }
  });
  // one click sets up a format: documentaries are landscape, calmer and longer
  const chooseStyle = (style: string) => setOpts((o) => (o ? {
    ...o, style, script: o.style === style ? o.script : "", scenes: o.style === style ? o.scenes : [],
    ...(style === "documentary"
      ? { aspect: "16:9", transition: "fade", clip_max: 7, music_volume: 0.12, size: 46, position: "bottom", concat: "sequential" }
      : { aspect: "9:16", transition: "none", clip_max: 5, music_volume: 0.2, size: 60, concat: "random" }),
  } : o));
  useEffect(() => {  // Ctrl+K > Video · Documentary / Short video (also when the page was not open yet)
    if (!opts) return;
    const apply = () => { const style = take("video-style"); if (typeof style === "string") { chooseStyle(style); setTab("studio"); } };
    apply();
    window.addEventListener("kanga:video-style", apply);
    return () => window.removeEventListener("kanga:video-style", apply);
  });
  const generateTerms = () => run("terms", async () => {
    const k = await api.post<{ terms: string[] }>("/api/video/terms", { subject: opts?.subject, script: opts?.script });
    set("terms", k.terms);
  });
  const splitScenes = () => run("split", async () => {
    const r = await api.post<{ scenes: Scene[] }>("/api/video/split", { script: opts?.script });
    set("scenes", r.scenes);
    setTab("scenes");
  });
  const videoVoice = prefs?.engines?.video_voice;
  const voiceLocal = (videoVoice?.mode === "inherit" ? prefs?.engines?.tts.mode : videoVoice?.mode) !== "api";
  const previewVoice = () => run("voice", async () => {
    const sample = opts?.script.split(/(?<=[.!?])\s/)[0] || t("video.voice_sample");
    const response = await fetch("/api/voice/tts", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text: sample.slice(0, 300), voice: voiceLocal ? opts?.voice : "", speed: opts?.voice_rate, cap: "video_voice" }) });
    if (!response.ok) throw new Error(t("error.voice.missing"));
    const url = URL.createObjectURL(await response.blob());
    voiceAudio.current?.pause();
    voiceAudio.current = new Audio(url);
    voiceAudio.current.volume = Math.min(1, (opts?.voice_volume || 1) / 2);
    voiceAudio.current.play();
  });
  const start = (withScenes: boolean) => run("start", async () => {
    if (!opts) return;
    if (!opts.subject.trim() && !opts.script.trim() && !(withScenes && opts.scenes.length)) { toast(t("video.need_subject"), "error"); return; }
    setResults([]);
    const body = { ...opts, scenes: withScenes ? opts.scenes : [] };
    setJob(await api.post<Job>("/api/video/generate", body));
  });
  const cancel = () => job && api.post(`/api/video/jobs/${job.id}/cancel`).catch(fail);

  const stockMissing = opts && ((opts.source === "pexels" && !info?.pexels) || (opts.source === "pixabay" && !info?.pixabay));
  const running = job?.status === "running";

  const preview = useMemo<CSSProperties>(() => {
    if (!opts) return {};
    const scale = 0.3;
    return {
      fontFamily: `${FONT_CSS[opts.font] || "KangaPoppins"}, sans-serif`, color: opts.color, fontSize: Math.max(9, opts.size * scale * (opts.aspect === "16:9" ? 0.75 : 1)),
      WebkitTextStroke: opts.stroke_width ? `${Math.max(0.4, opts.stroke_width * scale)}px ${opts.stroke_color}` : undefined,
      textShadow: opts.stroke_width ? `0 1px 2px ${opts.stroke_color}` : undefined,
      top: opts.position === "top" ? "8%" : opts.position === "center" ? "50%" : opts.position === "custom" ? `${opts.position_custom}%` : undefined,
      bottom: opts.position === "bottom" ? "12%" : undefined,
      transform: opts.position === "center" || opts.position === "custom" ? "translateY(-50%)" : undefined,
    };
  }, [opts]);

  if (!info || !opts) return <div className="page-inner"><Loader2 className="spin" /></div>;

  return (
    <div className="page-inner">
      <div className="head">
        <div><h1>{t("video.title")}</h1><p>{t("video.subtitle")}</p></div>
        <div className="tabs">
          <button className={`tab ${tab === "studio" ? "on" : ""}`} onClick={() => setTab("studio")}><Clapperboard size={14} />{t("video.studio")}</button>
          <button className={`tab ${tab === "scenes" ? "on" : ""}`} onClick={() => setTab("scenes")}><Film size={14} />{t("video.scenes")}{opts.scenes.length ? ` · ${opts.scenes.length}` : ""}</button>
        </div>
      </div>
      {!info.available && <Callout kind="err">{t("error.video.ffmpeg_missing")}</Callout>}

      {tab === "studio" && (
        <div className="video-grid">
          {/* 1 - script */}
          <section className="card stack">
            <h3 className="card-title"><Type size={16} />{t("video.script_settings")}</h3>
            <div className="grid-2">
              {(["short", "documentary"] as const).map((style) => (
                <button key={style} className={`option ${(opts.style || "short") === style ? "on" : ""}`} onClick={() => chooseStyle(style)}>
                  {style === "short" ? <Film size={18} /> : <Clapperboard size={18} />}
                  <b>{t(`video.style_${style}`)}</b><span className="faint">{t(`video.style_${style}_hint`)}</span>
                </button>
              ))}
            </div>
            {opts.style === "documentary" && <span className="faint">{t("video.documentary_hint")}</span>}
            <Field label={t("video.subject")}>
              <input className="input" value={opts.subject} placeholder={t("video.subject_placeholder")} onChange={(e) => set("subject", e.target.value)}
                onKeyDown={(e) => { if (e.key === "Enter" && opts.subject.trim()) generateScript(); }} />
            </Field>
            <div className="grid-2">
              <Field label={t("video.language")}>
                <select className="select" value={opts.language} onChange={(e) => set("language", e.target.value)}>
                  {BRIDGE_LANGUAGES.map((c) => <option key={c} value={c}>{languageName(c, lang)}</option>)}
                </select>
              </Field>
              {opts.style === "documentary" ? (
                <Field label={t("video.minutes")}>
                  <select className="select" value={opts.minutes || 5} onChange={(e) => set("minutes", Number(e.target.value))}>
                    {[3, 5, 8, 10, 12, 15, 20].map((n) => <option key={n} value={n}>{n}</option>)}
                  </select>
                </Field>
              ) : (
                <Field label={t("video.paragraphs")}>
                  <select className="select" value={opts.paragraphs} onChange={(e) => set("paragraphs", Number(e.target.value))}>
                    {[1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map((n) => <option key={n} value={n}>{n}</option>)}
                  </select>
                </Field>
              )}
            </div>
            <EnginePicker cap="video_script" compact><LocalChat /></EnginePicker>
            <button className="btn primary" disabled={!!busy || !opts.subject.trim()} onClick={generateScript}>
              {busy === "script" ? <Loader2 size={15} className="spin" /> : <Sparkles size={15} />}{t("video.generate_script")}</button>
            <Field label={t("video.script")} hint={t("video.script_hint")}>
              <textarea className="textarea" rows={9} value={opts.script} placeholder={t("video.script_placeholder")}
                onChange={(e) => setOpts({ ...opts, script: e.target.value, scenes: [] })} />
            </Field>
            <Field label={t("video.keywords")} hint={t("video.keywords_hint")}>
              <div className="row nowrap">
                <input className="input" value={opts.terms.join(", ")} placeholder="ocean, sunrise, city timelapse"
                  onChange={(e) => set("terms", e.target.value.split(",").map((s) => s.trim()).filter(Boolean))} />
                <button className="btn sm" disabled={!!busy || (!opts.subject.trim() && !opts.script.trim())} onClick={generateTerms} title={t("video.generate_keywords")}>
                  {busy === "terms" ? <Loader2 size={14} className="spin" /> : <Wand2 size={14} />}</button>
              </div>
            </Field>
          </section>

          {/* 2 - video + audio */}
          <div className="stack">
            <section className="card stack">
              <h3 className="card-title"><Film size={16} />{t("video.video_settings")}</h3>
              <Field label={t("video.source")}>
                <select className="select" value={opts.source} onChange={(e) => set("source", e.target.value)}>
                  {info.sources.map((s) => <option key={s} value={s}>{t(`video.source.${s}`)}</option>)}
                </select>
              </Field>
              {["auto", "pexels", "pixabay"].includes(opts.source) && (
                <details className="stock-keys" open={stockMissing || undefined}>
                  <summary className="label">{t("engines.stock")}{info.pexels || info.pixabay ? " ✓" : ""}</summary>
                  <div className="stack" style={{ gap: 8 }}>
                    <span className="faint">{t("engines.stock_text")}</span>
                    {opts.source !== "pixabay" && <KeyField name="pexels_key" label="Pexels" link="https://www.pexels.com/api/" />}
                    {opts.source !== "pexels" && <KeyField name="pixabay_key" label="Pixabay" link="https://pixabay.com/api/docs/" />}
                  </div>
                </details>
              )}
              {opts.source === "auto" && <span className="faint">{info.pexels || info.pixabay ? t("video.auto_stock") : info.image_ready && opts.style !== "documentary" ? t("video.auto_ai") : t("video.source.wikimedia")}</span>}
              {(opts.source === "ai" || opts.source === "auto") && (
                <>
                  <span className="label">{t("video.ai_footage")}</span>
                  <EnginePicker cap="video_image" compact><LocalImage /></EnginePicker>
                  <Field label={t("video.ai_style")}><input className="input" value={opts.ai_style} onChange={(e) => set("ai_style", e.target.value)} /></Field>
                </>
              )}
              {opts.source === "gallery" && (
                <div className="pick-grid">
                  {gallery.length ? gallery.map((g) => {
                    const on = opts.gallery_items.includes(g.id);
                    const thumb = thumbOf(g);
                    return (
                      <button key={g.id} className={`pick ${on ? "on" : ""}`} title={g.title} onClick={() => set("gallery_items", on ? opts.gallery_items.filter((x) => x !== g.id) : [...opts.gallery_items, g.id])}>
                        {thumb ? <img src={thumb} alt="" loading="lazy" /> : <Images size={18} />}
                      </button>
                    );
                  }) : <span className="faint">{t("video.gallery_empty")}</span>}
                </div>
              )}
              <Field label={t("video.aspect")}>
                <div className="grid-3">
                  {info.aspects.map((a) => (
                    <button key={a} className={`option compact ${opts.aspect === a ? "on" : ""}`} onClick={() => set("aspect", a)}>
                      <span className="aspect-icon" style={{ aspectRatio: ASPECT_RATIO[a] }} /><b>{a}</b><span className="faint">{t(`video.aspect.${a}`)}</span>
                    </button>
                  ))}
                </div>
              </Field>
              <div className="grid-2">
                <Field label={t("video.concat")}>
                  <select className="select" value={opts.concat} onChange={(e) => set("concat", e.target.value)}>
                    {info.concat.map((c) => <option key={c} value={c}>{t(`video.concat.${c}`)}</option>)}
                  </select>
                </Field>
                <Field label={t("video.transition")}>
                  <select className="select" value={opts.transition} onChange={(e) => set("transition", e.target.value)}>
                    {info.transitions.map((c) => <option key={c} value={c}>{t(`video.transition.${c}`)}</option>)}
                  </select>
                </Field>
                <Field label={`${t("video.clip_max")} · ${opts.clip_max}s`}>
                  <input type="range" min={2} max={10} value={opts.clip_max} onChange={(e) => set("clip_max", Number(e.target.value))} />
                </Field>
                <Field label={`${t("video.count")} · ${opts.count}`}>
                  <input type="range" min={1} max={5} value={opts.count} onChange={(e) => set("count", Number(e.target.value))} />
                </Field>
              </div>
            </section>

            <section className="card stack">
              <h3 className="card-title"><Volume2 size={16} />{t("video.audio_settings")}</h3>
              <EnginePicker cap="video_voice" compact>
                <div className="row nowrap">
                  <select className="select" value={opts.voice} onChange={(e) => set("voice", e.target.value)}>
                    <option value="">{t("video.voice_auto")}</option>
                    {info.voices.map((v) => <option key={v} value={v}>{v.replace(/^vits-piper-|^kokoro-/, "")}</option>)}
                  </select>
                  <button className="btn sm" disabled={!!busy} onClick={previewVoice} title={t("video.preview_voice")}>
                    {busy === "voice" ? <Loader2 size={14} className="spin" /> : <Play size={14} />}</button>
                </div>
                {!info.voices.length && <Callout kind="warn">{t("video.no_voice")} <a href="#/voice">{t("nav.voice")}</a></Callout>}
              </EnginePicker>
              <div className="grid-2">
                <Field label={`${t("video.voice_volume")} · ${opts.voice_volume.toFixed(1)}`}>
                  <input type="range" min={0.6} max={5} step={0.1} value={opts.voice_volume} onChange={(e) => set("voice_volume", Number(e.target.value))} />
                </Field>
                <Field label={`${t("video.voice_rate")} · ${opts.voice_rate.toFixed(2)}×`}>
                  <input type="range" min={0.7} max={1.5} step={0.05} value={opts.voice_rate} onChange={(e) => set("voice_rate", Number(e.target.value))} />
                </Field>
              </div>
              <Field label={<span className="row nowrap" style={{ gap: 6 }}><Music size={14} />{t("video.music")}</span>}>
                <div className="row nowrap">
                  <select className="select" value={opts.music} onChange={(e) => set("music", e.target.value)}>
                    {["none", "random", "file"].map((m) => <option key={m} value={m}>{t(`video.music.${m}`)}</option>)}
                  </select>
                  {opts.music === "file" && (
                    <select className="select" value={opts.music_file} onChange={(e) => set("music_file", e.target.value)}>
                      <option value="">—</option>
                      {info.music.map((m) => <option key={m} value={m}>{m}</option>)}
                      {audioItems.map((a) => <option key={a.id} value={`gallery:${a.id}`}>{t("nav.gallery")}: {a.title || a.id}</option>)}
                    </select>
                  )}
                </div>
              </Field>
              {opts.music === "random" && !info.music.length && <span className="faint">{t("video.music_folder")}</span>}
              {opts.music !== "none" && (
                <Field label={`${t("video.music_volume")} · ${Math.round(opts.music_volume * 100)}%`}>
                  <input type="range" min={0} max={1} step={0.05} value={opts.music_volume} onChange={(e) => set("music_volume", Number(e.target.value))} />
                </Field>
              )}
            </section>
          </div>

          {/* 3 - subtitles + preview */}
          <section className="card stack">
            <h3 className="card-title"><Subtitles size={16} />{t("video.subtitle_settings")}<span className="spacer" />
              <Switch checked={opts.subtitles} onChange={(v) => set("subtitles", v)} /></h3>
            <div className="sub-preview" style={{ aspectRatio: ASPECT_RATIO[opts.aspect] }}>
              {opts.subtitles && <span className="sub-line" style={preview}>{t("video.preview_text")}</span>}
            </div>
            {opts.subtitles && (
              <>
                <div className="grid-2">
                  <Field label={t("video.font")}>
                    <select className="select" value={opts.font} onChange={(e) => set("font", e.target.value)}>
                      {info.fonts.map((f) => <option key={f} value={f}>{f}</option>)}
                    </select>
                  </Field>
                  <Field label={t("video.position")}>
                    <select className="select" value={opts.position} onChange={(e) => set("position", e.target.value)}>
                      {info.positions.map((p) => <option key={p} value={p}>{t(`video.position.${p}`)}</option>)}
                    </select>
                  </Field>
                </div>
                {opts.position === "custom" && (
                  <Field label={`${t("video.position_custom")} · ${opts.position_custom}%`}>
                    <input type="range" min={5} max={95} value={opts.position_custom} onChange={(e) => set("position_custom", Number(e.target.value))} />
                  </Field>
                )}
                <div className="grid-2">
                  <Field label={t("video.color")}><input className="color" type="color" value={opts.color} onChange={(e) => set("color", e.target.value)} /></Field>
                  <Field label={t("video.stroke_color")}><input className="color" type="color" value={opts.stroke_color} onChange={(e) => set("stroke_color", e.target.value)} /></Field>
                  <Field label={`${t("video.size")} · ${opts.size}`}><input type="range" min={30} max={120} value={opts.size} onChange={(e) => set("size", Number(e.target.value))} /></Field>
                  <Field label={`${t("video.stroke_width")} · ${opts.stroke_width}`}><input type="range" min={0} max={10} step={0.5} value={opts.stroke_width} onChange={(e) => set("stroke_width", Number(e.target.value))} /></Field>
                </div>
              </>
            )}
          </section>
        </div>
      )}

      {tab === "scenes" && (
        <section className="card stack">
          <h3 className="card-title"><Film size={16} />{t("video.scenes")}<span className="spacer" />
            <button className="btn sm" disabled={!!busy || !opts.script.trim()} onClick={splitScenes}><RefreshCw size={14} />{t("video.split")}</button></h3>
          <p className="muted" style={{ margin: 0 }}>{t("video.scenes_hint")}</p>
          {!opts.scenes.length && <Callout>{t("video.no_scenes")}</Callout>}
          {opts.scenes.map((scene, index) => (
            <div key={index} className="scene">
              <div className="scene-num">{index + 1}</div>
              <div className="stack grow" style={{ gap: 6 }}>
                <textarea className="textarea" rows={2} value={scene.text}
                  onChange={(e) => set("scenes", opts.scenes.map((s, j) => (j === index ? { ...s, text: e.target.value } : s)))} />
                <input className="input" value={scene.prompt} placeholder={t("video.scene_prompt")}
                  onChange={(e) => set("scenes", opts.scenes.map((s, j) => (j === index ? { ...s, prompt: e.target.value, media: [] } : s)))} />
                <div className="row" style={{ gap: 6 }}>
                  {scene.media.map((m, k) => (
                    <span key={k} className="media-chip">
                      {m.gallery && m.kind !== "video" ? <img src={`/api/gallery/${m.gallery}/file/image.png`} alt="" onError={(e) => { (e.target as HTMLImageElement).style.display = "none"; }} /> : <Film size={13} />}
                      {m.source ? `${m.source}${m.credit ? ` · ${m.credit}` : ""}` : m.gallery ? t("nav.gallery") : ""}
                    </span>
                  ))}
                  {!scene.media.length && <span className="faint">{t("video.media_auto")}</span>}
                  <span className="spacer" />
                  <button className="btn ghost sm" onClick={() => setPicker({ scene: index })}><Images size={13} />{t("video.pick_media")}</button>
                  {scene.media.length > 0 && <button className="btn ghost sm" onClick={() => set("scenes", opts.scenes.map((s, j) => (j === index ? { ...s, media: [] } : s)))}><RefreshCw size={13} />{t("video.new_media")}</button>}
                </div>
              </div>
              <div className="stack" style={{ gap: 2 }}>
                <button className="btn ghost sm icon" disabled={index === 0} onClick={() => { const s = [...opts.scenes]; [s[index - 1], s[index]] = [s[index], s[index - 1]]; set("scenes", s); }}><ArrowUp size={14} /></button>
                <button className="btn ghost sm icon" disabled={index === opts.scenes.length - 1} onClick={() => { const s = [...opts.scenes]; [s[index + 1], s[index]] = [s[index], s[index + 1]]; set("scenes", s); }}><ArrowDown size={14} /></button>
                <button className="btn ghost sm icon danger" onClick={() => set("scenes", opts.scenes.filter((_, j) => j !== index))}><Trash2 size={14} /></button>
              </div>
            </div>
          ))}
          <div className="row">
            <button className="btn" onClick={() => set("scenes", [...opts.scenes, { text: "", prompt: "", media: [] }])}><Plus size={15} />{t("video.add_scene")}</button>
          </div>
        </section>
      )}

      {results.length > 0 && (
        <section className="card stack" style={{ marginTop: 16 }}>
          <h3 className="card-title"><Clapperboard size={16} />{t("video.done")}</h3>
          <div className="video-results">
            {results.map((id) => (
              <div key={id} className="stack" style={{ gap: 8 }}>
                <video src={`/api/gallery/${id}/file/video.mp4`} poster={`/api/gallery/${id}/file/thumb.jpg`} controls preload="metadata" />
                <div className="row">
                  <a className="btn sm" href={`/api/gallery/${id}/file/video.mp4?download=1`}><Download size={14} />{t("common.download")}</a>
                  <a className="btn sm ghost" href={`/api/gallery/${id}/file/youtube.txt?download=1`} title={t("video.youtube_pack")}><Youtube size={14} />{t("video.youtube_text")}</a>
                  {opts.aspect !== "9:16" && <a className="btn sm ghost" href={`/api/gallery/${id}/file/youtube-thumbnail.jpg?download=1`}><Images size={14} />{t("video.youtube_thumb")}</a>}
                  <a className="btn sm ghost" href={`/api/gallery/${id}/file/subtitles.srt?download=1`}><Subtitles size={14} />{t("video.subtitles_file")}</a>
                  <button className="btn sm ghost" onClick={() => go("video", id)}><Film size={14} />{t("video.edit_scenes")}</button>
                  <button className="btn sm ghost" onClick={() => go("gallery")}><Images size={14} />{t("nav.gallery")}</button>
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      <section className="card stack video-run">
        {running ? (
          <>
            <div className="row between">
              <b>{t(`video.stage.${job!.stage}`)} <span className="faint">{job!.detail}</span></b>
              <button className="btn sm danger" onClick={cancel}><Square size={13} />{t("common.cancel")}</button>
            </div>
            <Progress value={job!.percent} />
            <span className="faint">{Math.round(job!.percent)}%{eta(job!)} · {t("video.keep_working")}</span>
          </>
        ) : (
          <div className="row between">
            <span className="faint">{t("video.footer_hint")}</span>
            <div className="row">
              {tab === "scenes" && opts.scenes.length > 0 && (
                <button className="btn primary lg" disabled={!!busy || !info.available} onClick={() => start(true)}><Clapperboard size={18} />{t("video.render_scenes")}</button>
              )}
              {tab === "studio" && (
                <>
                  <button className="btn lg" disabled={!!busy || !opts.script.trim()} onClick={splitScenes}><Film size={17} />{t("video.edit_scenes")}</button>
                  <button className="btn primary lg" disabled={!!busy || !info.available} onClick={() => start(false)}>
                    {busy === "start" ? <Loader2 size={18} className="spin" /> : <Clapperboard size={18} />}{t("video.generate")}</button>
                </>
              )}
            </div>
          </div>
        )}
        {job?.status === "failed" && <Callout kind="err">{t(`error.${job.error?.split(":")[0]}`)} <span className="faint">{job.error?.split(":").slice(1).join(":")}</span></Callout>}
      </section>

      {picker !== null && (
        <Modal title={t("video.pick_media")} onClose={() => setPicker(null)} width={760}>
          <div className="pick-grid large">
            {gallery.length ? gallery.map((g) => {
              const thumb = thumbOf(g);
              return (
                <button key={g.id} className="pick" title={g.title} onClick={() => {
                  if (picker.scene !== undefined) set("scenes", opts.scenes.map((s, j) => (j === picker.scene ? { ...s, media: [{ gallery: g.id, kind: g.kind }] } : s)));
                  setPicker(null);
                }}>{thumb ? <img src={thumb} alt="" loading="lazy" /> : <Images size={18} />}</button>
              );
            }) : <span className="faint">{t("video.gallery_empty")}</span>}
          </div>
          <div className="row" style={{ marginTop: 12 }}><button className="btn ghost" onClick={() => setPicker(null)}><X size={14} />{t("common.cancel")}</button></div>
        </Modal>
      )}
    </div>
  );
}
