import { useEffect, useRef } from "react";
import { api, ApiError } from "../api";
import { useStore } from "../store";

/**
 * Everything typed and chosen on a page is saved on the drive as you go (within
 * a second) and restored the next time the page opens - on this PC or another.
 * `restore` receives the saved draft once, before anything is written back.
 * While the vault is locked nothing is read or written: the saved draft is
 * restored after unlocking instead of being overwritten.
 */
export function useDraft<T extends object>(page: string, value: T, restore: (draft: Partial<T>) => void, enabled = true) {
  const { status } = useStore();
  const unlocked = status?.vault.unlocked;
  const ready = useRef(false);
  const restoreRef = useRef(restore);
  restoreRef.current = restore;

  useEffect(() => {
    if (ready.current) return;
    let alive = true;
    api.get<{ draft: Partial<T> | null }>(`/api/drafts/${page}`)
      .then((r) => {
        if (!alive) return;
        if (r.draft && typeof r.draft === "object") restoreRef.current(r.draft);
        setTimeout(() => { ready.current = true; }, 50);
      })
      .catch((e) => {
        // locked: try again after unlocking; any other failure: start empty but keep saving
        if (alive && !(e instanceof ApiError && e.status === 423)) ready.current = true;
      });
    return () => { alive = false; };
  }, [page, unlocked]);

  const json = JSON.stringify(value);
  useEffect(() => {
    if (!enabled || !ready.current) return;
    const id = setTimeout(() => { api.put(`/api/drafts/${page}`, { draft: JSON.parse(json) }).catch(() => {}); }, 600);
    return () => clearTimeout(id);
  }, [page, json, enabled]);
}
