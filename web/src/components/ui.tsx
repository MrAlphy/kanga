import { AlertTriangle, ArrowLeftRight, CheckCircle2, Info, Pause, Play, X, XCircle } from "lucide-react";
import type { ReactNode } from "react";
import { api, fmtBytes, fmtEta } from "../api";
import type { Job } from "../api";
import { languageName } from "../i18n";
import { useStore } from "../store";

export function Toasts() {
  const { toasts } = useStore();
  return (
    <div className="toasts" role="status" aria-live="polite">
      {toasts.map((t) => (
        <div key={t.id} className={`toast ${t.kind}`}>
          {t.kind === "ok" ? <CheckCircle2 size={18} /> : t.kind === "error" ? <XCircle size={18} /> : <Info size={18} />}
          <span>{t.text}</span>
        </div>
      ))}
    </div>
  );
}

export const Progress = ({ value, indeterminate = false }: { value: number; indeterminate?: boolean }) => (
  <div className={`progress ${indeterminate ? "ind" : ""}`}><div style={{ width: `${Math.max(0, Math.min(100, value))}%` }} /></div>
);

export function Switch({ checked, onChange, label }: { checked: boolean; onChange: (v: boolean) => void; label?: ReactNode }) {
  return (
    <label className="row nowrap" style={{ cursor: "pointer", gap: 10 }}>
      <span className="switch"><input type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} /><span /></span>
      {label && <span>{label}</span>}
    </label>
  );
}

export const Field = ({ label, hint, children }: { label: ReactNode; hint?: ReactNode; children: ReactNode }) => (
  <div className="field">{label !== "" && <label>{label}</label>}{children}{hint && <span className="faint">{hint}</span>}</div>
);

export function Callout({ kind = "info", children, icon }: { kind?: "info" | "warn" | "err" | "ok" | "accent"; children: ReactNode; icon?: ReactNode }) {
  const Icon = kind === "err" ? XCircle : kind === "warn" ? AlertTriangle : kind === "ok" ? CheckCircle2 : Info;
  return <div className={`callout ${kind}`}>{icon ?? <Icon size={17} />}<div className="grow">{children}</div></div>;
}

export const Empty = ({ icon, title, children }: { icon: ReactNode; title: string; children?: ReactNode }) => (
  <div className="empty">{icon}<h3>{title}</h3>{children}</div>
);

export function Modal({ title, children, footer, onClose, width }: { title: ReactNode; children: ReactNode; footer?: ReactNode; onClose?: () => void; width?: number }) {
  return (
    <div className="backdrop" onMouseDown={(e) => e.target === e.currentTarget && onClose?.()}>
      <div className="modal" role="dialog" aria-modal="true" style={width ? { width: `min(${width}px, 100%)` } : undefined}>
        <div className="modal-head row between"><h2>{title}</h2>{onClose && <button className="btn ghost icon" onClick={onClose}><X size={18} /></button>}</div>
        <div className="modal-body">{children}</div>
        {footer && <div className="modal-foot">{footer}</div>}
      </div>
    </div>
  );
}

export function DownloadRow({ job }: { job: Job }) {
  const { t, fail } = useStore();
  const act = (action: string) => api.post(`/api/downloads/${job.id}/${action}`).catch(fail);
  const active = ["running", "queued", "verifying"].includes(job.status);
  return (
    <div className="stack" style={{ gap: 6 }}>
      <div className="row between nowrap">
        <b className="ellipsis" style={{ fontSize: 13 }}>{job.label}</b>
        <div className="row nowrap" style={{ gap: 3 }}>
          <span className={`tag ${job.status === "error" ? "err" : job.status === "done" ? "ok" : ""}`}>{t(`dl.${job.status}`)}</span>
          {job.status === "running" && <button className="btn ghost sm icon" title={t("dl.pause")} onClick={() => act("pause")}><Pause size={14} /></button>}
          {(job.status === "paused" || job.status === "error") && <button className="btn ghost sm icon" title={t("dl.resume")} onClick={() => act("resume")}><Play size={14} /></button>}
          {(active || job.status === "paused" || job.status === "error") && <button className="btn ghost sm icon" title={t("dl.cancel")} onClick={() => act("cancel")}><X size={14} /></button>}
        </div>
      </div>
      <Progress value={job.percent} indeterminate={job.status === "queued"} />
      <div className="row between faint">
        <span>{job.status === "verifying" ? t("dl.verifying_hint") : `${fmtBytes(job.received)} / ${fmtBytes(job.total)}`}</span>
        <span>{job.status === "running" && job.speed ? `${job.speed} MB/s · ${fmtEta(job.eta)}` : ""}</span>
      </div>
      {job.error && <span className="faint" style={{ color: "var(--err)" }}>{job.error}</span>}
    </div>
  );
}

/** The translation bridge toggle: user language <-> model language. */
export function BridgeToggle({ value, onChange }: { value: boolean; onChange: (v: boolean) => void }) {
  const { prefs, t, lang } = useStore();
  if (!prefs || prefs.user_language === prefs.model_language) return null; // nothing to translate
  return (
    <button className={`chip ${value ? "on" : ""}`} onClick={() => onChange(!value)} title={t("bridge.hint")}>
      <ArrowLeftRight size={13} />
      {languageName(prefs.user_language, lang)} ⇄ {languageName(prefs.model_language, lang)}
      <span className="faint">{value ? t("common.on") : t("common.off")}</span>
    </button>
  );
}

export function DownloadsPanel({ kinds }: { kinds?: string[] }) {
  const { live, t } = useStore();
  const jobs = live.downloads.filter((d) => d.status !== "done" && d.status !== "cancelled" && (!kinds || kinds.includes(d.kind)));
  if (!jobs.length) return null;
  return (
    <section className="card">
      <h3 className="card-title">{t("dl.title")}</h3>
      <div className="stack" style={{ gap: 14 }}>{jobs.map((j) => <DownloadRow key={j.id} job={j} />)}</div>
    </section>
  );
}
