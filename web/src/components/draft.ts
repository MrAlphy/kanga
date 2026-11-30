import { useEffect, useRef } from "react";
import { api } from "../api";

/**
 * Everything typed and chosen on a page is saved on the drive as you go (within
 * a second) and restored the next time the page opens - on this PC or another.
 * `restore` receives the saved draft once, before anything is written back.
 */
export function useDraft<T extends object>(page: string, value: T, restore: (draft: Partial<T>) => void, enabled = true) {
  const ready = useRef(false);
  const restoreRef = useRef(restore);
  restoreRef.current = restore;

  useEffect(() => {
    let alive = true;
    ready.current = false;
    api.get<{ draft: Partial<T> | null }>(`/api/drafts/${page}`)
      .then((r) => { if (alive && r.draft && typeof r.draft === "object") restoreRef.current(r.draft); })
      .catch(() => { /* vault locked or offline: start empty */ })
      .finally(() => { if (alive) setTimeout(() => { ready.current = true; }, 50); });
    return () => { alive = false; };
  }, [page]);

  const json = JSON.stringify(value);
  useEffect(() => {
    if (!enabled || !ready.current) return;
    const id = setTimeout(() => { api.put(`/api/drafts/${page}`, { draft: JSON.parse(json) }).catch(() => {}); }, 600);
    return () => clearTimeout(id);
  }, [page, json, enabled]);
}
