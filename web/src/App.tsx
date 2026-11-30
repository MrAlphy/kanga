import { Clapperboard, Cpu, Globe, HardDrive, Image as ImageIcon, Images, Languages, Lock, MessageSquare, Mic, PenLine, Search, Settings as Cog } from "lucide-react";
import { useEffect, useState } from "react";
import type { ReactNode } from "react";
import { api } from "./api";
import { CommandPalette, emit } from "./components/palette";
import { Toasts } from "./components/ui";
import BrowserPage from "./pages/Browser";
import ChatPage from "./pages/Chat";
import DrivePage from "./pages/Drive";
import GalleryPage from "./pages/Gallery";
import ImagePage from "./pages/Image";
import ModelsPage from "./pages/Models";
import SettingsPage from "./pages/Settings";
import TranslatePage from "./pages/Translate";
import VideoPage from "./pages/Video";
import VaultScreen from "./pages/Vault";
import VoicePage from "./pages/Voice";
import Welcome from "./pages/Welcome";
import WritePage from "./pages/Write";
import type { Page } from "./store";
import { useStore } from "./store";

const NAV: [Page, typeof Cpu][] = [
  ["chat", MessageSquare], ["write", PenLine], ["image", ImageIcon], ["video", Clapperboard], ["voice", Mic], ["translate", Languages],
  ["gallery", Images], ["models", Cpu], ["browser", Globe], ["drive", HardDrive],
];

// Pages where you type and choose things stay alive in the background once opened, so
// switching pages never loses work (they also save a draft to the drive as you go).
// Pages that only show the drive's current state are rebuilt fresh on every visit.
const KEEP: Page[] = ["chat", "write", "image", "video", "voice", "translate"];

function render(page: Page): ReactNode {
  switch (page) {
    case "chat": return <ChatPage />;
    case "write": return <WritePage />;
    case "image": return <ImagePage />;
    case "video": return <VideoPage />;
    case "voice": return <VoicePage />;
    case "translate": return <TranslatePage />;
    case "gallery": return <GalleryPage />;
    case "models": return <ModelsPage />;
    case "browser": return <BrowserPage />;
    case "drive": return <DrivePage />;
    case "settings": return <SettingsPage />;
    default: return null;
  }
}

export default function App() {
  const { page, go, t, status, live, prefs, refresh, langReady } = useStore();
  const [opened, setOpened] = useState<Page[]>([]);
  useEffect(() => {
    if (KEEP.includes(page)) setOpened((list) => (list.includes(page) ? list : [...list, page]));
  }, [page]);
  const vault = live.vault ?? status?.vault;
  const downloading = live.downloads.filter((d) => ["running", "verifying", "queued"].includes(d.status)).length;
  const llm = live.llm ?? status?.llm;

  if (!langReady) return <div className="shell boot"><img className="logo" src="/icon.svg" alt="Kanga" /></div>;

  return (
    <div className="shell">
      <nav className="rail">
        <img className="logo" src="/icon.svg" alt="Kanga" title={`Kanga ${status?.version ?? ""}`} />
        {NAV.map(([id, Icon]) => (
          <button key={id} className={`rail-btn ${page === id ? "on" : ""}`} onClick={() => go(id)}>
            <Icon size={19} />
            {t(`nav.${id}`)}
            {id === "models" && downloading > 0 && <span className="badge">{downloading}</span>}
            {id === "video" && live.video?.status === "running" && <span className="badge live">{Math.round(Number(live.video.percent) || 0)}%</span>}
          </button>
        ))}
        <div className="rail-spacer" />
        <button className="rail-btn palette-btn" title={`${t("palette.placeholder")} (Ctrl+K)`} onClick={() => emit("palette")}><Search size={18} />Ctrl K</button>
        <div title={llm?.model || t("brain.idle")} style={{ marginBottom: 6 }}>
          <span className={`dot ${llm?.loading ? "warn pulse" : llm?.running ? "ok" : ""}`} />
        </div>
        {vault?.enabled && (
          <button className="rail-btn" title={t("vault.lock_now")} onClick={() => api.post("/api/vault/lock").then(refresh)}>
            <Lock size={18} />{t("vault.lock")}
          </button>
        )}
        <button className={`rail-btn ${page === "settings" ? "on" : ""}`} onClick={() => go("settings")}><Cog size={19} />{t("nav.settings")}</button>
      </nav>
      <main className="page" style={{ overflow: "hidden" }}>
        {KEEP.filter((id) => opened.includes(id) || id === page).map((id) => (
          <div key={id} className="page-slot" hidden={id !== page} style={id === "chat" ? { overflow: "hidden" } : undefined}>{render(id)}</div>
        ))}
        {!KEEP.includes(page) && <div key={page} className="page-slot">{render(page)}</div>}
      </main>
      {vault?.enabled && !vault.unlocked && <VaultScreen />}
      {prefs && !prefs.onboarded && !(vault?.enabled && !vault.unlocked) && <Welcome />}
      <CommandPalette />
      <Toasts />
    </div>
  );
}
