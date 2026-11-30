import { Copy, FolderOpen, Gauge, HardDrive, Loader2, Power, Usb } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { api, fmtBytes } from "../api";
import type { LocalModel } from "../api";
import { Callout, Progress, Switch } from "../components/ui";
import { useStore } from "../store";

interface DriveInfo { root: string; total: number; free: number; filesystem: string; label: string; type: string; has_kanga?: boolean; is_current?: boolean }

export default function DrivePage() {
  const { t, fail, toast, system, live } = useStore();
  const [drives, setDrives] = useState<DriveInfo[]>([]);
  const [speed, setSpeed] = useState<{ write_mb_s: number; read_mb_s: number; verdict: string } | null>(null);
  const [busy, setBusy] = useState("");
  const [target, setTarget] = useState("");
  const [models, setModels] = useState<LocalModel[]>([]);
  const [include, setInclude] = useState<string[]>([]);
  const [withData, setWithData] = useState(false);
  const clone = live.clone as { running?: boolean; percent?: number; status?: string; current?: string; target?: string; error?: string };

  const [liveStats, setLiveStats] = useState<{ ram_total_gb: number; ram_used_gb: number; gpu: { used_gb: number; total_gb: number; util: number; temp: number } | null } | null>(null);
  useEffect(() => {
    const tick = () => api.get<NonNullable<typeof liveStats>>("/api/system/live").then(setLiveStats).catch(() => {});
    tick();
    const id = setInterval(tick, 2000);
    return () => clearInterval(id);
  }, []);

  const load = useCallback(() => {
    api.get<{ drives: DriveInfo[] }>("/api/usb/drives").then((r) => setDrives(r.drives)).catch(fail);
    api.get<{ items: LocalModel[] }>("/api/llm/models").then((r) => setModels(r.items)).catch(() => {});
  }, [fail]);
  useEffect(() => { load(); }, [load]);

  const drive = system?.drive;
  const storage = system?.storage || {};
  const totalModels = (storage.models_llm || 0) + (storage.models_image || 0) + (storage.models_voice || 0);
  const others = drives.filter((d) => !d.is_current && d.type !== "cdrom" && d.type !== "network");

  const test = async () => { setBusy("speed"); try { setSpeed(await api.post("/api/usb/speed")); } catch (e) { fail(e); } finally { setBusy(""); } };
  const start = async () => {
    const parts = include.map((id) => `llm/${id.split("/")[0]}`);
    try {
      await api.post("/api/usb/clone", { target, models: [...new Set(parts), ...(include.includes("__image") ? ["image"] : []), ...(include.includes("__voice") ? ["voice", "stt"] : [])], data: withData });
      toast(t("drive.clone_started"));
    } catch (e) { fail(e); }
  };

  return (
    <div className="page-inner">
      <div className="head">
        <div><h1>{t("drive.title")}</h1><p>{t("drive.subtitle")}</p></div>
        <div className="row">
          <button className="btn" onClick={() => api.post("/api/open", { target: "root" }).catch(fail)}><FolderOpen size={15} />{t("drive.open")}</button>
          <button className="btn danger" onClick={() => confirm(t("drive.eject_confirm")) && api.post("/api/shutdown").then(() => document.body.innerHTML = `<div style="display:grid;place-items:center;height:100vh;font:16px system-ui;color:#aaa">${t("drive.ejected")}</div>`)}><Power size={15} />{t("drive.eject")}</button>
        </div>
      </div>
      <div className="split">
        <div>
          <section className="card stack">
            <h3 className="card-title"><Usb size={16} />{drive?.label || drive?.root || t("drive.this_drive")}<span className="spacer" />
              <span className={`tag ${drive?.type === "removable" ? "ok" : ""}`}>{t(`drive.type.${drive?.type || "fixed"}`)}</span>
              {drive?.filesystem && <span className="tag">{drive.filesystem}</span>}</h3>
            {drive && <><Progress value={((drive.total - drive.free) / drive.total) * 100} /><span className="faint">{t("drive.usage", { used: fmtBytes(drive.total - drive.free), total: fmtBytes(drive.total), free: fmtBytes(drive.free) })}</span></>}
            {drive?.fat32_warning && <Callout kind="warn">{t("drive.fat32")}</Callout>}
            <span className="faint mono">{drive?.kanga_root}</span>
            <div className="grid-3">
              <div className="stat"><span className="faint">{t("drive.models")}</span><b>{fmtBytes(totalModels)}</b></div>
              <div className="stat"><span className="faint">{t("drive.gallery")}</span><b>{fmtBytes(storage.gallery || 0)}</b></div>
              <div className="stat"><span className="faint">{t("drive.chats")}</span><b>{fmtBytes((storage.chats || 0) + (storage.docs || 0))}</b></div>
            </div>
          </section>

          <section className="card stack">
            <h3 className="card-title"><Copy size={16} />{t("drive.clone")}</h3>
            <p className="muted" style={{ margin: 0 }}>{t("drive.clone_hint")}</p>
            {!others.length ? <Callout>{t("drive.no_targets")}</Callout> : (
              <div className="grid-2">
                {others.map((d) => (
                  <button key={d.root} className={`option ${target === d.root ? "on" : ""}`} onClick={() => setTarget(d.root)}>
                    <h4><HardDrive size={15} />{d.label || d.root} <span className="faint">{d.root}</span></h4>
                    <p>{d.filesystem} · {t("drive.free", { free: fmtBytes(d.free) })}{d.has_kanga ? ` · ${t("drive.has_kanga")}` : ""}</p>
                    {d.filesystem.toUpperCase() === "FAT32" && <span className="tag warn" style={{ width: "fit-content" }}>FAT32</span>}
                  </button>
                ))}
              </div>
            )}
            {target && (
              <>
                <div className="label">{t("drive.include")}</div>
                <div className="chips">
                  {models.map((m) => <button key={m.id} className={`chip ${include.includes(m.id) ? "on" : ""}`} onClick={() => setInclude((s) => (s.includes(m.id) ? s.filter((x) => x !== m.id) : [...s, m.id]))}>{m.name} · {m.size_gb} GB</button>)}
                  {["__image", "__voice"].map((id) => <button key={id} className={`chip ${include.includes(id) ? "on" : ""}`} onClick={() => setInclude((s) => (s.includes(id) ? s.filter((x) => x !== id) : [...s, id]))}>{t(`drive.${id.slice(2)}_models`)}</button>)}
                </div>
                <Switch checked={withData} onChange={setWithData} label={t("drive.with_data")} />
                <button className="btn primary" disabled={!!clone?.running} onClick={start}>{clone?.running ? <Loader2 size={15} className="spin" /> : <Usb size={15} />}{t("drive.clone_go")}</button>
              </>
            )}
            {clone?.status && (
              <div className="stack" style={{ gap: 6 }}>
                <Progress value={clone.percent || 0} />
                <span className="faint">{clone.status === "done" ? t("drive.clone_done", { target: clone.target }) : clone.status === "error" ? clone.error : `${clone.percent}% · ${clone.current || ""}`}</span>
              </div>
            )}
          </section>
        </div>
        <aside className="stack">
          <section className="card stack">
            <h3 className="card-title"><Gauge size={16} />{t("drive.speed")}</h3>
            <p className="faint" style={{ margin: 0 }}>{t("drive.speed_hint")}</p>
            <button className="btn" disabled={busy === "speed"} onClick={test}>{busy === "speed" ? <Loader2 size={15} className="spin" /> : <Gauge size={15} />}{t("drive.run_test")}</button>
            {speed && (
              <>
                <div className="grid-2"><div className="stat"><span className="faint">{t("drive.read")}</span><b>{speed.read_mb_s} MB/s</b></div><div className="stat"><span className="faint">{t("drive.write")}</span><b>{speed.write_mb_s} MB/s</b></div></div>
                <Callout kind={speed.verdict === "fast" ? "ok" : speed.verdict === "ok" ? "info" : "warn"}>{t(`drive.verdict.${speed.verdict}`)}</Callout>
              </>
            )}
          </section>
          {liveStats && (
            <section className="card stack">
              <h3 className="card-title">{t("drive.monitor")}</h3>
              <span className="faint">RAM · {liveStats.ram_used_gb} / {liveStats.ram_total_gb} GB</span>
              <Progress value={(liveStats.ram_used_gb / liveStats.ram_total_gb) * 100} />
              {liveStats.gpu && (
                <>
                  <span className="faint">VRAM · {liveStats.gpu.used_gb} / {liveStats.gpu.total_gb} GB · {liveStats.gpu.util}% · {liveStats.gpu.temp}°C</span>
                  <Progress value={(liveStats.gpu.used_gb / liveStats.gpu.total_gb) * 100} />
                </>
              )}
            </section>
          )}
          <section className="card stack">
            <h3 className="card-title">{t("drive.host")}</h3>
            <span className="faint">{system?.hardware.best_gpu?.name || t("models.cpu_only")} · {system?.hardware.ram_total_gb} GB RAM</span>
            <span className="faint">{t("drive.host_hint")}</span>
          </section>
        </aside>
      </div>
    </div>
  );
}
