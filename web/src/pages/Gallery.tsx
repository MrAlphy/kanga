import { Clapperboard, Copy, Download, FileAudio, FileText, Heart, Images, Lock, Package, Play, Search, Trash2, X, Youtube } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "../api";
import type { GalleryItem } from "../api";
import { Markdown } from "../components/Markdown";
import { Empty } from "../components/ui";
import { useStore } from "../store";

function clock(seconds: number): string {
  const s = Math.round(seconds);
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

const KINDS = ["", "image", "video", "audio", "transcript", "document"];

export default function GalleryPage() {
  const { t, fail, toast, sub, status, go } = useStore();
  const [items, setItems] = useState<GalleryItem[]>([]);
  const [kind, setKind] = useState(KINDS.includes(sub) ? sub : "");
  const [query, setQuery] = useState("");
  const [favorites, setFavorites] = useState(false);
  const [open, setOpen] = useState<GalleryItem | null>(null);
  const [text, setText] = useState("");
  const [selected, setSelected] = useState<string[]>([]);

  const load = useCallback(() => {
    const q = new URLSearchParams({ kind, q: query, favorites: String(favorites) });
    api.get<{ items: GalleryItem[] }>(`/api/gallery?${q}`).then((r) => setItems(r.items)).catch(fail);
  }, [kind, query, favorites, fail]);
  useEffect(() => { const id = setTimeout(load, 200); return () => clearTimeout(id); }, [load, status?.vault.unlocked]);

  useEffect(() => {
    if (!open) return setText("");
    const name = open.files?.find((f) => f.endsWith(".md") || f.endsWith(".txt"));
    if (name) fetch(`/api/gallery/${open.id}/file/${name}`).then((r) => r.text()).then(setText).catch(() => setText(""));
  }, [open]);

  const fav = async (item: GalleryItem) => {
    try {
      const next = await api.patch<GalleryItem>(`/api/gallery/${item.id}`, { favorite: !item.favorite });
      setItems((all) => all.map((x) => (x.id === item.id ? next : x)));
      if (open?.id === item.id) setOpen(next);
    } catch (e) { fail(e); }
  };

  const remove = async (item: GalleryItem) => {
    if (!confirm(t("gallery.confirm_delete"))) return;
    await api.del(`/api/gallery/${item.id}`).catch(fail);
    setSelected((ids) => ids.filter((id) => id !== item.id));
    setOpen(null); load();
  };

  const exportZip = async () => {
    try {
      const blob = await api.blob("/api/gallery/export", { ids: selected });
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob); a.download = "kanga-export.zip"; a.click();
      toast(t("gallery.exported", { n: selected.length }));
    } catch (e) { fail(e); }
  };

  const locked = useMemo(() => items.filter((i) => i.locked).length, [items]);
  const mainFile = (item: GalleryItem) => item.files?.[0] || "";

  return (
    <div className="page-inner">
      <div className="head">
        <div><h1>{t("gallery.title")}</h1><p>{t("gallery.subtitle", { n: items.length })}</p></div>
        <div className="row">
          {selected.length > 0 && <button className="btn" onClick={exportZip}><Package size={15} />{t("gallery.export", { n: selected.length })}</button>}
        </div>
      </div>
      <div className="row" style={{ marginBottom: 16 }}>
        <div className="tabs">{KINDS.map((k) => <button key={k} className={`tab ${kind === k ? "on" : ""}`} onClick={() => setKind(k)}>{t(`gallery.kind.${k || "all"}`)}</button>)}</div>
        <button className={`chip ${favorites ? "on" : ""}`} onClick={() => setFavorites(!favorites)}><Heart size={13} />{t("gallery.favorites")}</button>
        <span className="grow" />
        <div style={{ position: "relative", width: 260 }}>
          <Search size={14} style={{ position: "absolute", left: 10, top: 11, color: "var(--text-3)" }} />
          <input className="input" style={{ paddingLeft: 30 }} placeholder={t("gallery.search")} value={query} onChange={(e) => setQuery(e.target.value)} />
        </div>
      </div>
      {locked > 0 && <p className="faint"><Lock size={12} /> {t("gallery.locked_items", { n: locked })}</p>}
      {!items.length ? <Empty icon={<Images size={40} />} title={t("gallery.empty")}><p>{t("gallery.empty_hint")}</p></Empty> : (
        <div className="gallery">
          {items.map((item) => (
            <div key={item.id} className="tile" onClick={() => !item.locked && setOpen(item)}>
              <div className="media">
                {item.locked ? <Lock size={28} /> : item.kind === "image" ? <img src={`/api/gallery/${item.id}/file/${item.files?.find((f) => /^image\./.test(f)) || "image.png"}`} loading="lazy" alt="" /> :
                  item.kind === "video" ? <span className="video-thumb"><img src={`/api/gallery/${item.id}/file/thumb.jpg`} loading="lazy" alt="" /><span className="play"><Play size={20} fill="currentColor" /></span>{Number(item.duration) > 0 && <span className="duration">{clock(Number(item.duration))}</span>}{item.files?.includes("youtube.txt") && <span className="yt"><Youtube size={13} /></span>}</span> :
                  item.kind === "audio" || item.kind === "transcript" ? <FileAudio size={34} /> : <FileText size={34} />}
              </div>
              {!item.locked && (
                <>
                  <button className="btn sm icon fav" style={{ background: "rgba(0,0,0,.45)", border: 0 }} onClick={(e) => { e.stopPropagation(); fav(item); }}>
                    <Heart size={14} fill={item.favorite ? "#ff6b9a" : "none"} color={item.favorite ? "#ff6b9a" : "#fff"} />
                  </button>
                  <input type="checkbox" style={{ position: "absolute", top: 12, left: 12 }} checked={selected.includes(item.id)} onClick={(e) => e.stopPropagation()}
                    onChange={() => setSelected((s) => (s.includes(item.id) ? s.filter((x) => x !== item.id) : [...s, item.id]))} />
                </>
              )}
              <div className="info">
                <div className="ellipsis"><b>{item.locked ? t("vault.locked_item") : item.title || t(`gallery.kind.${item.kind}`)}</b></div>
                <div className="faint">{new Date(item.created * 1000).toLocaleString()}</div>
              </div>
            </div>
          ))}
        </div>
      )}

      {open && (
        <div className="lightbox" onClick={(e) => e.target === e.currentTarget && setOpen(null)}>
          <div className="view" onClick={(e) => e.target === e.currentTarget && setOpen(null)}>
            {open.kind === "image" ? <img src={`/api/gallery/${open.id}/file/${open.files?.find((f) => /^image\./.test(f)) || "image.png"}`} alt="" /> :
              open.kind === "video" ? <video src={`/api/gallery/${open.id}/file/video.mp4`} poster={`/api/gallery/${open.id}/file/thumb.jpg`} controls autoPlay style={{ maxWidth: "100%", maxHeight: "86vh", borderRadius: 12 }} /> :
              open.kind === "audio" || open.kind === "transcript" ? (
                <div className="card" style={{ width: "min(640px, 90%)" }}>
                  <audio controls style={{ width: "100%" }} src={`/api/gallery/${open.id}/file/${open.files?.find((f) => f.endsWith(".wav"))}`} />
                  {(open.text || text) && <p style={{ whiteSpace: "pre-wrap" }}>{open.text || text}</p>}
                </div>
              ) : <div className="card" style={{ width: "min(860px, 92%)", maxHeight: "85vh", overflow: "auto" }}><Markdown text={text} /></div>}
          </div>
          <aside className="side stack">
            <div className="row between"><b>{t(`gallery.kind.${open.kind}`)}</b><button className="btn ghost icon" onClick={() => setOpen(null)}><X size={18} /></button></div>
            {open.prompt && <><span className="label">{t("image.prompt")}</span><p style={{ margin: 0 }}>{open.prompt}</p></>}
            {open.final_prompt && open.final_prompt !== open.prompt && <><span className="label">{t("image.sent_prompt")}</span><p className="faint" style={{ margin: 0 }}>{open.final_prompt}</p></>}
            {open.params && <div className="chips">{Object.entries(open.params).map(([k, v]) => <span key={k} className="tag">{k}: {v}</span>)}</div>}
            <span className="faint">{new Date(open.created * 1000).toLocaleString()}</span>
            <div className="row">
              <button className="btn sm" onClick={() => fav(open)}><Heart size={14} fill={open.favorite ? "currentColor" : "none"} />{t("gallery.favorite")}</button>
              <a className="btn sm" href={`/api/gallery/${open.id}/file/${mainFile(open)}?download=true`}><Download size={14} />{t("common.download")}</a>
              <button className="btn sm danger" onClick={() => remove(open)}><Trash2 size={14} />{t("common.delete")}</button>
            </div>
            {open.kind === "video" && <button className="btn sm primary" style={{ width: "fit-content" }} onClick={() => go("video", open.id)}><Clapperboard size={14} />{t("video.edit_scenes")}</button>}
            {open.kind === "video" && open.files?.includes("youtube.txt") && (
              <div className="stack" style={{ gap: 8 }}>
                <span className="label row" style={{ gap: 6 }}><Youtube size={14} />{t("video.youtube_pack")}</span>
                {open.files.includes("youtube-thumbnail.jpg") && <img src={`/api/gallery/${open.id}/file/youtube-thumbnail.jpg`} alt="" style={{ borderRadius: 8, width: "100%" }} />}
                <textarea className="textarea" readOnly rows={8} value={text} style={{ fontSize: 12 }} />
                <div className="row">
                  <button className="btn sm" onClick={() => { navigator.clipboard.writeText(text); toast(t("common.copied")); }}><Copy size={14} />{t("common.copy")}</button>
                  {open.files.includes("youtube-thumbnail.jpg") && <a className="btn sm ghost" href={`/api/gallery/${open.id}/file/youtube-thumbnail.jpg?download=true`}><Images size={14} />{t("video.youtube_thumb")}</a>}
                  <a className="btn sm ghost" href={`/api/gallery/${open.id}/file/subtitles.srt?download=true`}><FileText size={14} />{t("video.subtitles_file")}</a>
                </div>
              </div>
            )}
            {open.kind === "video" && !open.files?.includes("youtube.txt") && Array.isArray(open.credits) && open.credits.length > 0 && <span className="faint">{t("video.credits")}: {(open.credits as string[]).join(", ")}</span>}
            {status?.vault.enabled && <span className="tag ok" style={{ width: "fit-content" }}><Lock size={11} />{t("gallery.encrypted")}</span>}
          </aside>
        </div>
      )}
    </div>
  );
}
