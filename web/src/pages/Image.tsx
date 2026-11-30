import { Dice5, Download, ImagePlus, Loader2, Lock, Sparkles, Square, Unlock, Wand2, X } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { api, fileToDataUrl } from "../api";
import { EnginePicker } from "../components/engines";
import { Callout, DownloadsPanel, Field, Progress, Switch } from "../components/ui";
import { useDraft } from "../components/draft";
import { celebrate } from "../components/palette";
import { useStore } from "../store";

interface Pack { id: string; title: string; recipe: string; tags: string[]; steps: number; vram_gb: number; installed: boolean }
interface JobState { status: string; progress?: { stage?: string; completed?: number | null; total?: number | null }; preview?: string; items?: string[]; error?: { message?: string } | null; queue_position?: number }

const RATIOS: [string, number, number][] = [["1:1", 1024, 1024], ["4:5", 896, 1120], ["3:4", 864, 1152], ["2:3", 832, 1248], ["9:16", 768, 1344], ["16:9", 1344, 768], ["3:2", 1248, 832]];
const STYLES = ["photo", "cinematic", "anime", "illustration", "3d", "watercolor", "pixel", "product", "logo", "portrait"];
const STYLE_TEXT: Record<string, string> = {
  photo: "professional photograph, natural light, 50mm lens, high detail",
  cinematic: "cinematic film still, dramatic lighting, shallow depth of field, color graded",
  anime: "anime style, clean line art, vibrant colors, studio quality",
  illustration: "detailed digital illustration, rich colors, artstation quality",
  "3d": "3D render, octane render, soft global illumination, highly detailed",
  watercolor: "watercolor painting, soft washes, paper texture",
  pixel: "pixel art, 16-bit, crisp pixels, limited palette",
  product: "studio product photography, seamless background, softbox lighting",
  logo: "minimal flat vector logo, centered, simple shapes, white background",
  portrait: "studio portrait, rembrandt lighting, 85mm, sharp eyes",
};
const KEY = "kanga.image.v1";

export default function ImagePage() {
  const { t, fail, toast, prefs, save, go } = useStore();
  const saved = (() => { try { return JSON.parse(localStorage.getItem(KEY) || "{}"); } catch { return {}; } })();
  const [packs, setPacks] = useState<Pack[]>([]);
  const [pack, setPack] = useState<string>(saved.pack || "");
  const [prompt, setPrompt] = useState<string>(saved.prompt || "");
  const [negative, setNegative] = useState<string>(saved.negative || "");
  const [style, setStyle] = useState<string>(saved.style || "");
  const [ratio, setRatio] = useState<string>(saved.ratio || "1:1");
  const [steps, setSteps] = useState<number>(saved.steps || 0);
  const [cfg, setCfg] = useState<number>(saved.cfg ?? 0);
  const [seed, setSeed] = useState<number>(-1);
  const [lockSeed, setLockSeed] = useState(false);
  const [count, setCount] = useState<number>(saved.count || 1);
  const [enhance, setEnhance] = useState<boolean>(saved.enhance ?? false);
  const [init, setInit] = useState<string>("");
  const [strength, setStrength] = useState(0.6);
  const [job, setJob] = useState<{ id: string; final: string } | null>(null);
  const [state, setState] = useState<JobState | null>(null);
  const [results, setResults] = useState<string[]>([]);
  const [selected, setSelected] = useState(0);
  const timer = useRef<ReturnType<typeof setInterval> | null>(null);
  const initInput = useRef<HTMLInputElement | null>(null);
  const translateOn = prefs?.translate_image ?? true;

  useDraft("image", { pack, prompt, negative, style, ratio, steps, cfg, count, enhance, results }, (d) => {
    if (d.pack !== undefined) setPack(d.pack);
    if (d.prompt !== undefined) setPrompt(d.prompt);
    if (d.negative !== undefined) setNegative(d.negative);
    if (d.style !== undefined) setStyle(d.style);
    if (d.ratio !== undefined) setRatio(d.ratio);
    if (d.steps !== undefined) setSteps(d.steps);
    if (d.cfg !== undefined) setCfg(d.cfg);
    if (d.count !== undefined) setCount(d.count);
    if (d.enhance !== undefined) setEnhance(d.enhance);
    if (Array.isArray(d.results) && d.results.length) {  // skip images deleted from the gallery since
      Promise.all(d.results.map((id: string) => api.get(`/api/gallery/${id}`).then(() => id).catch(() => "")))
        .then((ids) => setResults((r) => (r.length ? r : ids.filter(Boolean))));
    }
  });

  const loadPacks = useCallback(() => api.get<{ items: Pack[] }>("/api/hub/image-packs").then((r) => {
    setPacks(r.items);
    setPack((p) => p || r.items.find((x) => x.installed)?.id || r.items[0]?.id || "");
  }).catch(() => {}), []);  // background poll: no error toasts on other pages
  useEffect(() => { loadPacks(); const id = setInterval(loadPacks, 8000); return () => clearInterval(id); }, [loadPacks]);
  useEffect(() => () => { if (timer.current) clearInterval(timer.current); }, []);

  const current = packs.find((p) => p.id === pack);

  const poll = (id: string) => {
    if (timer.current) clearInterval(timer.current);
    timer.current = setInterval(async () => {
      try {
        const s = await api.get<JobState>(`/api/image/jobs/${id}`);
        setState(s);
        if (["completed", "failed", "cancelled", "missing"].includes(s.status)) {
          clearInterval(timer.current!);
          timer.current = null;
          setJob(null);
          if (s.status === "completed" && s.items?.length) { setResults(s.items); setSelected(0); celebrate(t("nav.image")); }
          if (s.status === "failed") toast(`${t("image.failed")} ${s.error?.message || ""}`, "error");
        }
      } catch { /* transient */ }
    }, 700);
  };

  const imageLocal = prefs?.engines?.image.mode !== "api";
  const generate = async () => {
    if (!prompt.trim()) return;
    const [, width, height] = RATIOS.find((r) => r[0] === ratio) || RATIOS[0];
    const nextSeed = lockSeed && seed >= 0 ? seed : Math.floor(Math.random() * 2 ** 31);
    setSeed(nextSeed);
    setState({ status: "queued" });
    try {
      const full = style ? `${prompt}, ${STYLE_TEXT[style]}` : prompt;
      const r = await api.post<{ job_id: string; final_prompt: string }>("/api/image/generate", {
        prompt: full, negative, pack, width, height, steps: steps || undefined, cfg: cfg || undefined, seed: nextSeed, count,
        translate: translateOn, enhance, init_image: init || undefined, strength,
      });
      setJob({ id: r.job_id, final: r.final_prompt });
      poll(r.job_id);
    } catch (e) { setState(null); fail(e); }
  };

  const installPack = async (id: string) => {
    try { await api.post("/api/hub/image-install", { id }); toast(t("image.installing")); loadPacks(); } catch (e) { fail(e); }
  };

  const progress = state?.progress;
  const pct = progress?.total ? Math.round(((progress.completed || 0) / progress.total) * 100) : 0;
  const busy = !!job;
  const shown = results[selected];

  return (
    <div className="page-inner">
      <div className="head">
        <div><h1>{t("image.title")}</h1><p>{t("image.subtitle")}</p></div>
        <button className="btn" onClick={() => go("gallery", "image")}>{t("image.open_gallery")}</button>
      </div>
      <div className="split" style={{ gridTemplateColumns: "400px minmax(0,1fr)" }}>
        <aside className="stack">
          <section className="card stack">
            <EnginePicker cap="image" compact>
            <Field label={t("image.model")}>
              <select className="select" value={pack} onChange={(e) => setPack(e.target.value)}>
                {packs.map((p) => <option key={p.id} value={p.id}>{p.title} {p.installed ? "" : `· ${t("image.not_installed")}`}</option>)}
              </select>
            </Field>
            {current && !current.installed && (
              <Callout kind="accent">
                <div className="stack" style={{ gap: 8 }}>
                  <span>{t("image.pack_hint", { name: current.title, vram: current.vram_gb })}</span>
                  <button className="btn primary sm" onClick={() => installPack(current.id)}><Download size={14} />{t("image.install_pack")}</button>
                </div>
              </Callout>
            )}
            </EnginePicker>
            <Field label={t("image.prompt")}>
              <textarea className="textarea" rows={4} value={prompt} placeholder={t("image.prompt_placeholder")} onChange={(e) => setPrompt(e.target.value)}
                onKeyDown={(e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) generate(); }} />
            </Field>
            <div className="row">
              <Switch checked={translateOn} onChange={(v) => save({ translate_image: v })} label={t("image.translate")} />
              <Switch checked={enhance} onChange={setEnhance} label={t("image.enhance")} />
            </div>
            <div className="chips">
              {STYLES.map((s) => <button key={s} className={`chip ${style === s ? "on" : ""}`} onClick={() => setStyle(style === s ? "" : s)}>{t(`image.style.${s}`)}</button>)}
            </div>
            <div className="label">{t("image.ratio")}</div>
            <div className="chips">{RATIOS.map(([r]) => <button key={r} className={`chip ${ratio === r ? "on" : ""}`} onClick={() => setRatio(r)}>{r}</button>)}</div>
            <details>
              <summary className="label" style={{ cursor: "pointer" }}>{t("image.advanced")}</summary>
              <div className="stack" style={{ marginTop: 10 }}>
                <Field label={t("image.negative")}><input className="input" value={negative} onChange={(e) => setNegative(e.target.value)} placeholder={t("image.negative_placeholder")} /></Field>
                <div className="grid-2">
                  <Field label={`${t("image.steps")} · ${steps || t("common.auto")}`}><input type="range" min={0} max={50} value={steps} onChange={(e) => setSteps(Number(e.target.value))} /></Field>
                  <Field label={`CFG · ${cfg || t("common.auto")}`}><input type="range" min={0} max={12} step={0.5} value={cfg} onChange={(e) => setCfg(Number(e.target.value))} /></Field>
                </div>
                <Field label={t("image.seed")}>
                  <div className="row nowrap">
                    <input className="input" type="number" value={seed} onChange={(e) => setSeed(Number(e.target.value))} />
                    <button className="btn icon" title={t("image.lock_seed")} onClick={() => setLockSeed(!lockSeed)}>{lockSeed ? <Lock size={15} /> : <Unlock size={15} />}</button>
                    <button className="btn icon" onClick={() => setSeed(Math.floor(Math.random() * 2 ** 31))}><Dice5 size={15} /></button>
                  </div>
                </Field>
                <Field label={`${t("image.count")} · ${count}`}><input type="range" min={1} max={4} value={count} onChange={(e) => setCount(Number(e.target.value))} /></Field>
                <Field label={t("image.init")}>
                  {init ? (
                    <div className="row nowrap"><img src={init} alt="" style={{ width: 64, height: 64, objectFit: "cover", borderRadius: 8 }} />
                      <div className="grow"><span className="faint">{t("image.strength")} {strength}</span><input type="range" min={0.1} max={1} step={0.05} value={strength} onChange={(e) => setStrength(Number(e.target.value))} /></div>
                      <button className="btn ghost icon" onClick={() => setInit("")}><X size={15} /></button></div>
                  ) : <button className="btn sm" onClick={() => initInput.current?.click()}><ImagePlus size={14} />{t("image.pick_init")}</button>}
                  <input ref={initInput} type="file" accept="image/*" hidden onChange={async (e) => { const f = e.target.files?.[0]; if (f) setInit(await fileToDataUrl(f)); }} />
                </Field>
              </div>
            </details>
            <button className="btn primary lg" disabled={busy || !prompt.trim() || (imageLocal && !current?.installed)} onClick={generate}>
              {busy ? <Loader2 size={18} className="spin" /> : <Sparkles size={18} />}{t("image.generate")}
            </button>
            <span className="faint" style={{ textAlign: "center" }}><span className="kbd">Ctrl</span> + <span className="kbd">Enter</span></span>
          </section>
          <DownloadsPanel kinds={["image", "sd-runtime", "llm"]} />
        </aside>

        <section>
          <div className="canvas">
            {busy && state?.preview ? <img src={state.preview} alt="" style={{ filter: "blur(1px)" }} /> : shown ? (
              <img src={`/api/gallery/${shown}/file/image.png`} alt="" />
            ) : (
              <div className="stack" style={{ alignItems: "center", color: "var(--text-3)" }}><Wand2 size={42} /><span>{t("image.empty")}</span></div>
            )}
            {busy && (
              <div style={{ position: "absolute", left: 20, right: 20, bottom: 18 }} className="stack">
                <Progress value={pct} indeterminate={!pct} />
                <div className="row between faint"><span>{t(`image.stage.${progress?.stage || state?.status || "queued"}`)}</span>
                  <button className="btn sm" onClick={() => job && api.post(`/api/image/jobs/${job.id}/cancel`)}><Square size={13} />{t("common.cancel")}</button></div>
              </div>
            )}
          </div>
          {job?.final && job.final !== prompt && <p className="faint" style={{ marginTop: 10 }}>{t("image.sent_prompt")}: <i>{job.final}</i></p>}
          {results.length > 0 && (
            <>
              <div className="thumbs">{results.map((id, i) => <img key={id} src={`/api/gallery/${id}/file/image.png`} className={i === selected ? "on" : ""} onClick={() => setSelected(i)} alt="" />)}</div>
              <div className="row" style={{ marginTop: 10 }}>
                <a className="btn sm" href={`/api/gallery/${shown}/file/image.png?download=true`}><Download size={14} />{t("common.download")}</a>
                <button className="btn sm" onClick={async () => { const blob = await (await fetch(`/api/gallery/${shown}/file/image.png`)).blob(); setInit(await fileToDataUrl(new File([blob], "init.png"))); }}><ImagePlus size={14} />{t("image.use_as_init")}</button>
                <button className="btn sm" onClick={() => { setLockSeed(true); generate(); }}><Dice5 size={14} />{t("image.variation")}</button>
              </div>
            </>
          )}
        </section>
      </div>
    </div>
  );
}
