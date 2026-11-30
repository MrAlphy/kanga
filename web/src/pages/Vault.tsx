import { Loader2, Lock } from "lucide-react";
import { useState } from "react";
import { api } from "../api";
import { useStore } from "../store";

export default function VaultScreen() {
  const { t, refresh, toast } = useStore();
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [shake, setShake] = useState(false);

  const unlock = async () => {
    setBusy(true);
    try {
      await api.post("/api/vault/unlock", { password });
      setPassword("");
      await refresh();
    } catch {
      setShake(true);
      setTimeout(() => setShake(false), 500);
      toast(t("error.vault.bad_password"), "error");
    } finally { setBusy(false); }
  };

  return (
    <div className="lockscreen">
      <div className="lock-card stack" style={{ alignItems: "center", animation: shake ? "rise .1s 3" : undefined }}>
        <img className="hero-mark" src="/icon.svg" alt="" />
        <h2 style={{ margin: 0 }}>{t("vault.locked_title")}</h2>
        <p className="muted" style={{ margin: 0 }}>{t("vault.locked_text")}</p>
        <input className="input" type="password" autoFocus placeholder={t("vault.password")} value={password}
          onChange={(e) => setPassword(e.target.value)} onKeyDown={(e) => e.key === "Enter" && unlock()} style={{ textAlign: "center", fontSize: 16 }} />
        <button className="btn primary lg block" disabled={busy || !password} onClick={unlock}>{busy ? <Loader2 size={17} className="spin" /> : <Lock size={17} />}{t("vault.unlock")}</button>
        <span className="faint">{t("vault.no_recovery")}</span>
      </div>
    </div>
  );
}
