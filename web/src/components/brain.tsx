import { Check, Cpu } from "lucide-react";
import { useState } from "react";
import { EnginePicker } from "./engines";
import { LocalChat } from "./localChoices";
import { Modal } from "./ui";
import { useStore } from "../store";

/**
 * The AI that writes (chat, write, translate): a chip showing the current one,
 * and a window to switch it right here - a model on this PC, or any cloud API
 * with its key - without going to Settings.
 */
export function BrainChip() {
  const { t, status, live, prefs, go } = useStore();
  const [open, setOpen] = useState(false);
  const llm = live.llm ?? status?.llm;
  const engine = prefs?.engines?.chat;
  const cloud = engine && engine.mode !== "local";
  const label = cloud ? `☁ ${engine.model || engine.provider}`
    : (llm?.model || prefs?.llm_model) ? (llm?.model || prefs!.llm_model).split("/").pop()?.replace(/\.gguf$/i, "") : t("brain.idle");
  return (
    <>
      <button className="chip" onClick={() => setOpen(true)} title={t("chat.brain")}>
        <span className={`dot ${cloud ? "ok" : llm?.loading ? "warn pulse" : llm?.running ? "ok" : ""}`} />
        {label}
      </button>
      {open && (
        <Modal title={t("engines.title")} onClose={() => setOpen(false)} width={620}
          footer={<>
            <button className="btn ghost" onClick={() => { setOpen(false); go("models"); }}><Cpu size={14} />{t("nav.models")}</button>
            <span className="grow" />
            <button className="btn primary" onClick={() => setOpen(false)}><Check size={14} />OK</button>
          </>}>
          <EnginePicker cap="chat"><LocalChat /></EnginePicker>
        </Modal>
      )}
    </>
  );
}
