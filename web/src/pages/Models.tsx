import { Check, Cloud, Cpu, Download, Eye, HardDrive, Import, Loader2, Play, Power, Search, Server, Sparkles, Star, Terminal, Trash2, Zap } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { api, fmtCtx } from "../api";
import type { LocalModel, Plan, Prefs } from "../api";
import { Callout, DownloadsPanel, Field } from "../components/ui";
import { useStore } from "../store";

interface Rec { id: string; repo: string; title: string; params: number; active?: number; moe?: boolean; vision: boolean; tags: string[]; iq: number; est_size_gb: number; fit: string; plan: Plan; recommended: boolean; exact: boolean }
interface RepoFile { path: string; name: string; size_gb: number; quant: string; plan: Plan; score: number; quality: number; best?: boolean }
interface PlanInfo { meta: Record<string, number | string>; plan: Plan; max_context: Record<string, number>; measured: { tps?: number } }

const BACKENDS: [Prefs["llm_backend"], typeof Cpu][] = [["local", Cpu], ["ollama", Server], ["lmstudio", HardDrive], ["openai", Cloud]];
const PROFILES = ["smart", "context", "speed"] as const;

export function PlanBadges({ plan }: { plan: Plan }) {
  const { t } = useStore();
  const kind = !plan.fits ? "err" : plan.device === "gpu" ? "ok" : plan.device === "moe_offload" ? "accent" : "warn";
  return (
    <span className="row" style={{ gap: 5 }}>
      <span className={`tag ${kind}`}>{t(`fit.${plan.fits ? plan.device : "too_big"}`)}</span>
      <span className="tag">{fmtCtx(plan.ctx)} {t("models.ctx")}</span>
      <span className="tag">KV {plan.cache_type.toUpperCase()}</span>
    </span>
  );
}

export default function ModelsPage() {
  const { t, fail, toast, prefs, save, system, live, status, refresh } = useStore();
  const [recs, setRecs] = useState<Rec[]>([]);
  const [models, setModels] = useState<LocalModel[]>([]);
  const [active, setActive] = useState("");
  const [plans, setPlans] = useState<Record<string, PlanInfo>>({});
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<{ id: string; downloads: number; likes: number; updated: string }[]>([]);
  const [repo, setRepo] = useState<{ repo: string; files: RepoFile[]; architecture: Record<string, unknown> } | null>(null);
  const [external, setExternal] = useState<{ source: string; name: string; path: string; size_gb: number }[]>([]);
  const [detected, setDetected] = useState<{ ollama: string[]; lmstudio: string[] }>({ ollama: [], lmstudio: [] });
  const [busy, setBusy] = useState("");
  const [logs, setLogs] = useState<string[] | null>(null);
  const profile = prefs?.llm_profile || "smart";
  const llm = live.llm ?? status?.llm;

  const load = useCallback(async () => {
    try {
      const [r, m] = await Promise.all([
        api.get<{ items: Rec[] }>(`/api/hub/recommend?profile=${profile}`),
        api.get<{ items: LocalModel[]; active: string }>("/api/llm/models"),
      ]);
      setRecs(r.items); setModels(m.items); setActive(m.active);
      const entries = await Promise.all(m.items.map(async (x) => [x.id, await api.get<PlanInfo>(`/api/llm/plan?model=${encodeURIComponent(x.id)}&profile=${profile}`)] as const));
      setPlans(Object.fromEntries(entries));
    } catch (e) { fail(e); }
  }, [profile, fail]);

  const done = live.downloads.filter((d) => d.status === "done").length;
  useEffect(() => { load(); }, [load, done]);
  useEffect(() => {
    api.get<typeof detected>("/api/llm/detect").then(setDetected).catch(() => {});
    api.get<{ items: typeof external }>("/api/hub/external").then((r) => setExternal(r.items)).catch(() => {});
    const id = setTimeout(load, 8000); // catalogue warms up in the background
    return () => clearTimeout(id);
  }, [load]);

  const act = async (key: string, fn: () => Promise<unknown>, ok?: string) => {
    setBusy(key);
    try { await fn(); if (ok) toast(ok); await Promise.all([load(), refresh()]); } catch (e) { fail(e); } finally { setBusy(""); }
  };

  const search = () => act("search", async () => setResults((await api.get<{ items: typeof results }>(`/api/hub/search?q=${encodeURIComponent(query)}`)).items));
  const openRepo = (id: string) => act(id, async () => setRepo(await api.get(`/api/hub/repo?repo=${encodeURIComponent(id)}&profile=${profile}`)));
  const install = (body: Record<string, string>) => act(body.id || body.file || body.repo, () => api.post("/api/hub/install", { ...body, profile }), t("models.download_started"));

  const ctxOverride = prefs?.llm_context_override || 0;
  const activePlan = plans[active];

  return (
    <div className="page-inner">
      <div className="head">
        <div><h1>{t("models.title")}</h1><p>{t("models.subtitle")}</p></div>
        <div className="tabs">{PROFILES.map((p) => <button key={p} className={`tab ${profile === p ? "on" : ""}`} onClick={() => save({ llm_profile: p })} title={t(`profile.${p}_hint`)}>{t(`profile.${p}`)}</button>)}</div>
      </div>

      <div className="grid-4" style={{ marginBottom: 16 }}>
        {BACKENDS.map(([id, Icon]) => (
          <button key={id} className={`option ${prefs?.llm_backend === id ? "on" : ""}`} onClick={() => save({ llm_backend: id }).then(refresh)}>
            <h4><Icon size={16} />{t(`backend.${id}`)}</h4>
            <p>{t(`backend.${id}_desc`)}</p>
            {id === "ollama" && detected.ollama.length > 0 && <span className="tag ok" style={{ width: "fit-content" }}>{t("models.detected", { n: detected.ollama.length })}</span>}
            {id === "lmstudio" && detected.lmstudio.length > 0 && <span className="tag ok" style={{ width: "fit-content" }}>{t("models.detected", { n: detected.lmstudio.length })}</span>}
            {id === "local" && <span className="tag" style={{ width: "fit-content" }}>{t("models.on_drive", { n: models.length })}</span>}
          </button>
        ))}
      </div>

      {prefs && prefs.llm_backend !== "local" && (
        <section className="card grid-3" style={{ marginBottom: 16 }}>
          <Field label={t("models.server_url")}>
            <input className="input" defaultValue={prefs.llm_backend === "ollama" ? prefs.ollama_url : prefs.llm_backend === "lmstudio" ? prefs.lmstudio_url : prefs.openai_url}
              onBlur={(e) => save({ [prefs.llm_backend === "ollama" ? "ollama_url" : prefs.llm_backend === "lmstudio" ? "lmstudio_url" : "openai_url"]: e.target.value } as Partial<Prefs>)} />
          </Field>
          <Field label={t("models.model")}>
            <select className="select" value={prefs.remote_model} onChange={(e) => save({ remote_model: e.target.value })}>
              <option value="">{t("models.first_available")}</option>
              {(prefs.llm_backend === "ollama" ? detected.ollama : prefs.llm_backend === "lmstudio" ? detected.lmstudio : []).map((m) => <option key={m}>{m}</option>)}
            </select>
          </Field>
          {prefs.llm_backend === "openai" && <Field label="API key"><input className="input" type="password" defaultValue={prefs.openai_key} onBlur={(e) => save({ openai_key: e.target.value })} /></Field>}
        </section>
      )}

      <div className="split">
        <div>
          <section className="card">
            <h3 className="card-title"><HardDrive size={16} />{t("models.installed")}<span className="spacer" />
              {system && <span className="faint">{system.budget.gpu || t("models.cpu_only")} · {t("models.budget", { gb: system.budget.limit_gb })}</span>}</h3>
            {!models.length ? <p className="muted" style={{ margin: 0 }}>{t("models.none")}</p> : (
              <div className="list">
                {models.map((m) => {
                  const info = plans[m.id];
                  const isActive = m.id === active && prefs?.llm_backend === "local";
                  const running = isActive && llm?.running;
                  return (
                    <div key={m.id} className="list-item" style={{ alignItems: "flex-start" }}>
                      <div className="grow stack" style={{ gap: 4 }}>
                        <b className="row" style={{ gap: 6 }}>{m.name} {m.size_label && <span className="tag">{m.size_label}</span>} {m.quant && <span className="tag">{m.quant}</span>}
                          {m.vision && <span className="tag accent"><Eye size={11} />{t("models.vision")}</span>} {isActive && <span className="tag ok">{t("models.active")}</span>}</b>
                        <span className="faint">{m.size_gb} GB · {m.architecture} · {t("models.trained_ctx", { ctx: fmtCtx(m.context_length) })}{info?.measured?.tps ? ` · ${info.measured.tps} tok/s` : ""}</span>
                        {info && <PlanBadges plan={info.plan} />}
                      </div>
                      <div className="row nowrap">
                        {running ? <button className="btn sm" onClick={() => act("stop", () => api.post("/api/llm/stop"))}><Power size={14} />{t("models.stop")}</button> :
                          <button className="btn sm primary" disabled={!!busy || llm?.loading} onClick={() => act(m.id, () => api.post("/api/llm/start", { model: m.id }), t("models.loaded"))}>
                            {busy === m.id || (isActive && llm?.loading) ? <Loader2 size={14} className="spin" /> : <Play size={14} />}{t("models.load")}</button>}
                        <button className="btn sm ghost danger" onClick={() => confirm(t("models.confirm_delete")) && act("del", () => api.del(`/api/llm/models?id=${encodeURIComponent(m.id)}`))}><Trash2 size={14} /></button>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </section>

          <section className="card">
            <h3 className="card-title"><Sparkles size={16} />{t("models.picks")}</h3>
            <div className="list">
              {recs.map((r) => {
                const installed = models.some((m) => m.id.startsWith(r.repo.replace("/", "__")));
                const dl = live.downloads.find((d) => d.label.startsWith(r.repo.split("/")[1]) && ["queued", "running", "verifying"].includes(d.status));
                return (
                  <div key={r.id} className="list-item" style={{ alignItems: "flex-start" }}>
                    <div className="grow stack" style={{ gap: 4 }}>
                      <b className="row" style={{ gap: 6 }}>{r.title}
                        {r.recommended && <span className="tag accent"><Star size={11} fill="currentColor" />{t("models.best_for_you")}</span>}
                        {r.vision && <span className="tag"><Eye size={11} /></span>}
                        {r.tags.map((tag) => <span key={tag} className="tag">{t(`tag.${tag}`)}</span>)}</b>
                      <span className="faint">~{r.est_size_gb} GB · {r.moe && r.active ? t("models.moe", { total: r.params, active: r.active }) : `${r.params}B`} · {"★".repeat(r.iq)}{"☆".repeat(5 - r.iq)}</span>
                      <PlanBadges plan={r.plan} />
                    </div>
                    {installed ? <span className="tag ok"><Check size={12} />{t("common.installed")}</span> : dl ? <span className="tag accent">{Math.round(dl.percent)}%</span> : (
                      <div className="row nowrap">
                        <button className="btn sm ghost" onClick={() => openRepo(r.repo)}>{t("models.files")}</button>
                        <button className={`btn sm ${r.recommended ? "primary" : ""}`} disabled={!!busy || !r.plan.fits} onClick={() => install({ id: r.id })}>
                          {busy === r.id ? <Loader2 size={14} className="spin" /> : <Download size={14} />}{t("common.install")}</button>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          </section>

          <section className="card">
            <h3 className="card-title"><Search size={16} />{t("models.hf")}</h3>
            <div className="row nowrap">
              <input className="input" placeholder={t("models.hf_placeholder")} value={query} onChange={(e) => setQuery(e.target.value)} onKeyDown={(e) => e.key === "Enter" && search()} />
              <button className="btn" onClick={search} disabled={!!busy}>{busy === "search" ? <Loader2 size={15} className="spin" /> : <Search size={15} />}</button>
            </div>
            {repo ? (
              <div className="stack" style={{ marginTop: 12 }}>
                <div className="row between"><b>{repo.repo}</b><button className="btn ghost sm" onClick={() => setRepo(null)}>{t("common.back")}</button></div>
                {repo.architecture?.architecture ? <span className="faint">{String(repo.architecture.architecture)} · {String(repo.architecture.layers)} {t("models.layers")} · {t("models.trained_ctx", { ctx: fmtCtx(Number(repo.architecture.context_length)) })}{repo.architecture.hybrid ? ` · ${t("models.hybrid")}` : ""}</span> : null}
                <div className="list">
                  {repo.files.map((f) => (
                    <div key={f.path} className="list-item">
                      <div className="grow stack" style={{ gap: 4 }}>
                        <b className="row" style={{ gap: 6 }}>{f.name} {f.best && <span className="tag accent"><Star size={11} fill="currentColor" />{t("models.best_for_you")}</span>}</b>
                        <span className="faint">{f.size_gb} GB · {f.quant || "?"} · {t("models.quality")} {f.quality}</span>
                        <PlanBadges plan={f.plan} />
                      </div>
                      <button className="btn sm" disabled={!!busy} onClick={() => install({ repo: repo.repo, file: f.path })}><Download size={14} /></button>
                    </div>
                  ))}
                </div>
              </div>
            ) : (
              <div className="list" style={{ marginTop: 8 }}>
                {results.map((r) => (
                  <div key={r.id} className="list-item">
                    <div className="grow"><b>{r.id}</b><div className="faint">{r.downloads.toLocaleString()} ↓ · ♥ {r.likes} · {r.updated}</div></div>
                    <div className="row nowrap">
                      <button className="btn sm ghost" disabled={!!busy} onClick={() => openRepo(r.id)}>{t("models.files")}</button>
                      <button className="btn sm primary" disabled={!!busy} title={t("models.one_click_hint")} onClick={() => install({ repo: r.id })}>
                        {busy === r.id ? <Loader2 size={14} className="spin" /> : <Download size={14} />}{t("models.one_click")}</button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>

        <aside className="stack" style={{ position: "sticky", top: 20 }}>
          <section className="card stack">
            <h3 className="card-title"><Zap size={16} />{t("models.engine")}</h3>
            <div className="row between">
              <span className="row"><span className={`dot ${llm?.running ? "ok" : llm?.loading ? "warn pulse" : ""}`} />{llm?.running ? t("models.running") : llm?.loading ? t("brain.loading") : llm?.installed ? t("models.idle") : t("models.not_installed")}</span>
              {llm?.build && <span className="tag">llama.cpp {llm.build}</span>}
            </div>
            {llm?.running && llm.plan && <><span className="faint ellipsis">{llm.model}</span><PlanBadges plan={llm.plan} /></>}
            {llm?.error && <Callout kind="err">{t(`error.${llm.error}`)}</Callout>}
            {!llm?.installed && <button className="btn sm primary" onClick={() => act("rt", () => api.post("/api/llm/install"))}><Download size={14} />{t("models.install_runtime")}</button>}
            {activePlan && (
              <div className="stack" style={{ gap: 8 }}>
                <div className="label">{t("models.context_limit")}</div>
                <input type="range" min={0} max={Number(activePlan.meta.context_length) || 32768} step={4096} value={ctxOverride}
                  onChange={(e) => save({ llm_context_override: Number(e.target.value) })} />
                <span className="faint">{ctxOverride ? fmtCtx(ctxOverride) : t("models.auto_ctx", { ctx: fmtCtx(activePlan.plan.ctx) })} · {t("models.max_gpu", { f16: fmtCtx(activePlan.max_context.f16), q8: fmtCtx(activePlan.max_context.q8_0), q4: fmtCtx(activePlan.max_context.q4_0) })}</span>
                <span className="faint">{t("models.reload_hint")}</span>
              </div>
            )}
            <button className="btn sm ghost" onClick={async () => setLogs(logs ? null : (await api.get<{ lines: string[] }>("/api/llm/logs")).lines)}><Terminal size={14} />{t("models.logs")}</button>
            {logs && <div className="log">{logs.join("\n") || "…"}</div>}
          </section>
          <DownloadsPanel kinds={["llm", "llama-runtime"]} />
          {external.length > 0 && (
            <section className="card">
              <h3 className="card-title"><Import size={16} />{t("models.import")}</h3>
              <p className="faint" style={{ marginTop: 0 }}>{t("models.import_hint")}</p>
              <div className="list">
                {external.map((x) => (
                  <div key={x.path} className="list-item">
                    <div className="grow"><b className="ellipsis" style={{ display: "block" }}>{x.name}</b><span className="faint">{x.source} · {x.size_gb} GB</span></div>
                    <button className="btn sm" disabled={!!busy} onClick={() => act(x.path, () => api.post("/api/hub/import", { path: x.path, name: x.name }), t("models.imported"))}>
                      {busy === x.path ? <Loader2 size={14} className="spin" /> : <Import size={14} />}</button>
                  </div>
                ))}
              </div>
            </section>
          )}
        </aside>
      </div>
    </div>
  );
}
