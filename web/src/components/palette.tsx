import {
  Clapperboard, Cog, Cpu, Film, Globe, HardDrive, Image as ImageIcon, Images, Languages, Lock, MessageSquare,
  MessageSquarePlus, Mic, Moon, PenLine, Search, Sun, SunMoon,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import type { ReactNode } from "react";
import { api } from "../api";
import type { Page } from "../store";
import { useStore } from "../store";

interface Command { id: string; label: string; hint?: string; icon: ReactNode; run: () => void }

const pending = new Map<string, unknown>();

/** Fires an action on a page that stays alive in the background (see App.tsx). If the
 * page is not ready yet, the action waits until it calls `take(name)` on mount. */
export function emit(name: string, detail?: unknown) {
  pending.set(name, detail ?? true);
  window.dispatchEvent(new CustomEvent(`kanga:${name}`, { detail }));
}

/** The waiting action for `name`, if any (and clears it). */
export function take(name: string): unknown {
  const value = pending.get(name);
  pending.delete(name);
  return value;
}

const PAGES: [Page, typeof Cog][] = [
  ["chat", MessageSquare], ["write", PenLine], ["image", ImageIcon], ["video", Clapperboard], ["voice", Mic],
  ["translate", Languages], ["gallery", Images], ["models", Cpu], ["browser", Globe], ["drive", HardDrive], ["settings", Cog],
];

/** Ctrl+K: go anywhere or do anything by typing a few letters. */
export function CommandPalette() {
  const { t, go, save, status, refresh } = useStore();
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [index, setIndex] = useState(0);
  const input = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); setOpen((v) => !v); }
      else if (e.key === "Escape") setOpen(false);
    };
    const onOpen = () => setOpen(true);
    window.addEventListener("keydown", onKey);
    window.addEventListener("kanga:palette", onOpen);
    return () => { window.removeEventListener("keydown", onKey); window.removeEventListener("kanga:palette", onOpen); };
  }, []);
  useEffect(() => { if (open) { setQuery(""); setIndex(0); setTimeout(() => input.current?.focus(), 0); } }, [open]);

  const commands = useMemo<Command[]>(() => {
    const list: Command[] = [
      { id: "new-chat", label: t("chat.new"), icon: <MessageSquarePlus size={16} />, run: () => { go("chat"); emit("new-chat"); } },
      { id: "documentary", label: `${t("nav.video")} · ${t("video.style_documentary")}`, hint: t("video.style_documentary_hint"), icon: <Film size={16} />,
        run: () => { go("video"); emit("video-style", "documentary"); } },
      { id: "short", label: `${t("nav.video")} · ${t("video.style_short")}`, hint: t("video.style_short_hint"), icon: <Clapperboard size={16} />,
        run: () => { go("video"); emit("video-style", "short"); } },
      ...PAGES.map(([page, Icon]) => ({ id: `page-${page}`, label: t(`nav.${page}`), icon: <Icon size={16} />, run: () => go(page) })),
      { id: "theme-light", label: `${t("settings.theme")} · ${t("theme.light")}`, icon: <Sun size={16} />, run: () => { save({ theme: "light" }); } },
      { id: "theme-dark", label: `${t("settings.theme")} · ${t("theme.dark")}`, icon: <Moon size={16} />, run: () => { save({ theme: "dark" }); } },
      { id: "theme-system", label: `${t("settings.theme")} · ${t("theme.system")}`, icon: <SunMoon size={16} />, run: () => { save({ theme: "system" }); } },
    ];
    if (status?.vault.enabled) list.push({ id: "lock", label: t("vault.lock_now"), icon: <Lock size={16} />, run: () => { api.post("/api/vault/lock").then(refresh); } });
    return list;
  }, [t, go, save, status?.vault.enabled, refresh]);

  const shown = useMemo(() => {
    const q = query.trim().toLocaleLowerCase();
    if (!q) return commands;
    return commands.filter((c) => `${c.label} ${c.hint || ""}`.toLocaleLowerCase().includes(q));
  }, [commands, query]);

  if (!open) return null;
  const run = (c?: Command) => { if (!c) return; setOpen(false); c.run(); };
  return (
    <div className="backdrop palette-backdrop" onMouseDown={(e) => e.target === e.currentTarget && setOpen(false)}>
      <div className="palette" role="dialog" aria-modal="true">
        <div className="palette-search">
          <Search size={17} />
          <input ref={input} value={query} placeholder={t("palette.placeholder")} spellCheck={false}
            onChange={(e) => { setQuery(e.target.value); setIndex(0); }}
            onKeyDown={(e) => {
              if (e.key === "ArrowDown") { e.preventDefault(); setIndex((i) => Math.min(i + 1, shown.length - 1)); }
              else if (e.key === "ArrowUp") { e.preventDefault(); setIndex((i) => Math.max(i - 1, 0)); }
              else if (e.key === "Enter") { e.preventDefault(); run(shown[index]); }
            }} />
          <kbd>Esc</kbd>
        </div>
        <div className="palette-list">
          {shown.map((c, i) => (
            <button key={c.id} className={`palette-item ${i === index ? "on" : ""}`} onMouseEnter={() => setIndex(i)} onClick={() => run(c)}>
              {c.icon}<span className="grow">{c.label}</span>{c.hint && <span className="faint">{c.hint}</span>}
            </button>
          ))}
          {!shown.length && <div className="faint" style={{ padding: 14 }}>—</div>}
        </div>
      </div>
    </div>
  );
}

let originalTitle: string | null = null;

/** A soft two-note chime and a ✓ in the window title: something long just finished. */
export function celebrate(message: string) {
  try {
    const ctx = new AudioContext();
    [[660, 0], [880, 0.14]].forEach(([freq, at]) => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = "sine";
      osc.frequency.value = freq;
      gain.gain.setValueAtTime(0.0001, ctx.currentTime + at);
      gain.gain.exponentialRampToValueAtTime(0.12, ctx.currentTime + at + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + at + 0.5);
      osc.connect(gain).connect(ctx.destination);
      osc.start(ctx.currentTime + at);
      osc.stop(ctx.currentTime + at + 0.55);
    });
    setTimeout(() => ctx.close(), 1200);
  } catch { /* no audio device */ }
  if (document.hidden || !document.hasFocus()) {
    if (originalTitle === null) {
      originalTitle = document.title;
      const restore = () => {
        if (originalTitle !== null) document.title = originalTitle;
        originalTitle = null;
        window.removeEventListener("focus", restore);
      };
      window.addEventListener("focus", restore);
    }
    document.title = `✓ ${message}`;
  }
}
