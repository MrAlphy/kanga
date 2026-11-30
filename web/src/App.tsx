import { Clapperboard, Cpu, Globe, HardDrive, Image as ImageIcon, Images, Languages, Lock, MessageSquare, Mic, PenLine, Settings as Cog } from "lucide-react";
import { api } from "./api";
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

export default function App() {
  const { page, go, t, status, live, prefs, refresh, langReady } = useStore();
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
          </button>
        ))}
        <div className="rail-spacer" />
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
      <main className="page" style={page === "chat" ? { overflow: "hidden" } : undefined}>
        {page === "chat" && <ChatPage />}
        {page === "write" && <WritePage />}
        {page === "image" && <ImagePage />}
        {page === "video" && <VideoPage />}
        {page === "voice" && <VoicePage />}
        {page === "translate" && <TranslatePage />}
        {page === "gallery" && <GalleryPage />}
        {page === "models" && <ModelsPage />}
        {page === "browser" && <BrowserPage />}
        {page === "drive" && <DrivePage />}
        {page === "settings" && <SettingsPage />}
      </main>
      {vault?.enabled && !vault.unlocked && <VaultScreen />}
      {prefs && !prefs.onboarded && !(vault?.enabled && !vault.unlocked) && <Welcome />}
      <Toasts />
    </div>
  );
}
