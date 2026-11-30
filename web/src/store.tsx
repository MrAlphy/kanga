import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import type { ReactNode } from "react";
import { api, ApiError } from "./api";
import type { Job, LlmState, Prefs, Status, VaultState } from "./api";
import { isRtl, isSupported as isSupportedUi, loadLanguage, translate } from "./i18n";

export const PAGES = ["chat", "write", "image", "video", "voice", "translate", "gallery", "models", "browser", "drive", "settings"] as const;
export type Page = (typeof PAGES)[number];

interface Toast { id: number; kind: "ok" | "error" | "info"; text: string }

export interface SystemInfo {
  hardware: { ram_total_gb: number; cpu_threads: number; platform: string; gpus: { name: string; vram_gb: number }[]; best_gpu: { name: string; vram_gb: number } | null };
  probed: boolean;
  budget: { device: string; gpu: string; vram_gb: number; limit_gb: number; ram_gb: number };
  host: string;
  drive: { root: string; total: number; free: number; filesystem: string; label: string; type: string; portable: boolean; fat32_warning: boolean; kanga_root: string };
  storage: Record<string, number>;
}

export interface VideoJob { id: string; status: string; percent: number; stage: string; detail?: string; subject?: string; items?: string[]; error?: string }

interface Live { downloads: Job[]; llm: LlmState | null; vault: VaultState | null; clone: Record<string, unknown>; video: VideoJob | null; connected: boolean }

interface Store {
  status: Status | null;
  prefs: Prefs | null;
  system: SystemInfo | null;
  live: Live;
  page: Page;
  sub: string;
  lang: string;
  /** false while a non-English interface language is still loading (avoids an English flash) */
  langReady: boolean;
  go: (page: Page, sub?: string) => void;
  t: (key: string, params?: Record<string, unknown>) => string;
  toast: (text: string, kind?: Toast["kind"]) => void;
  fail: (error: unknown) => void;
  refresh: () => Promise<void>;
  save: (changes: Partial<Prefs>) => Promise<void>;
  toasts: Toast[];
}

const Ctx = createContext<Store | null>(null);
export const useStore = () => {
  const value = useContext(Ctx);
  if (!value) throw new Error("store missing");
  return value;
};

function parseHash(): [Page, string] {
  const [name, ...rest] = window.location.hash.replace(/^#\/?/, "").split("/");
  return [(PAGES as readonly string[]).includes(name) ? (name as Page) : "chat", rest.join("/")];
}

export function StoreProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<Status | null>(null);
  const [system, setSystem] = useState<SystemInfo | null>(null);
  const [[page, sub], setRoute] = useState<[Page, string]>(parseHash);
  const [toasts, setToasts] = useState<Toast[]>([]);
  const [live, setLive] = useState<Live>({ downloads: [], llm: null, vault: null, clone: {}, video: null, connected: false });
  const counter = useRef(0);

  const prefs = status?.prefs ?? null;
  const wanted = prefs?.ui_language || "en";
  const [lang, setLang] = useState("en");
  useEffect(() => { let alive = true; loadLanguage(wanted).then((code) => { if (alive) setLang(code); }); return () => { alive = false; }; }, [wanted]);
  const t = useCallback((key: string, params?: Record<string, unknown>) => translate(lang, key, params), [lang]);

  const toast = useCallback((text: string, kind: Toast["kind"] = "ok") => {
    const id = ++counter.current;
    setToasts((items) => [...items.slice(-3), { id, kind, text }]);
    setTimeout(() => setToasts((items) => items.filter((i) => i.id !== id)), kind === "error" ? 7000 : 3200);
  }, []);

  const fail = useCallback((error: unknown) => {
    if (error instanceof ApiError) {
      const detail = typeof error.data.detail === "string" && error.data.detail ? ` — ${error.data.detail}` : "";
      toast(t(`error.${error.key}`) + detail, "error");
    } else toast(String(error), "error");
  }, [t, toast]);

  const refresh = useCallback(async () => {
    try { setStatus(await api.get<Status>("/api/status")); } catch { /* events report connectivity */ }
  }, []);

  const save = useCallback(async (changes: Partial<Prefs>) => {
    const next = await api.post<Prefs>("/api/settings", changes);
    setStatus((s) => (s ? { ...s, prefs: next } : s));
  }, []);

  useEffect(() => {
    refresh();
    let alive = true;
    const loadSystem = async () => {
      try {
        const info = await api.get<SystemInfo>("/api/system");
        if (!alive) return;
        setSystem(info);
        if (!info.probed) setTimeout(loadSystem, 1200);
      } catch { setTimeout(loadSystem, 2500); }
    };
    loadSystem();
    const timer = setInterval(refresh, 6000);
    return () => { alive = false; clearInterval(timer); };
  }, [refresh]);

  useEffect(() => {
    let source: EventSource | null = null;
    let retry: ReturnType<typeof setTimeout>;
    const connect = () => {
      source = new EventSource("/api/events");
      source.onmessage = (e) => {
        const data = JSON.parse(e.data);
        setLive({ downloads: data.downloads ?? [], llm: data.llm ?? null, vault: data.vault ?? null, clone: data.clone ?? {}, video: data.video ?? null, connected: true });
      };
      source.onerror = () => { setLive((l) => ({ ...l, connected: false })); source?.close(); retry = setTimeout(connect, 2000); };
    };
    connect();
    return () => { source?.close(); clearTimeout(retry); };
  }, []);

  useEffect(() => {
    const onHash = () => setRoute(parseHash());
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  useEffect(() => {
    const root = document.documentElement;
    if (!prefs?.theme || prefs.theme === "system") root.removeAttribute("data-theme");
    else root.setAttribute("data-theme", prefs.theme);
    root.lang = lang;
    root.dir = isRtl(lang) ? "rtl" : "ltr";
  }, [prefs?.theme, lang]);

  const go = useCallback((next: Page, subRoute = "") => { window.location.hash = `/${next}${subRoute ? `/${subRoute}` : ""}`; }, []);

  // the boot screen only covers the very first load; a later language switch keeps the
  // current language on screen for the split second the new one takes to load
  const firstReady = useRef(false);
  if (prefs && (lang === wanted || !isSupportedUi(wanted))) firstReady.current = true;
  const langReady = !prefs || firstReady.current;
  const value = useMemo<Store>(() => ({ status, prefs, system, live, page, sub, lang, langReady, go, t, toast, fail, refresh, save, toasts }),
    [status, prefs, system, live, page, sub, lang, langReady, go, t, toast, fail, refresh, save, toasts]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
