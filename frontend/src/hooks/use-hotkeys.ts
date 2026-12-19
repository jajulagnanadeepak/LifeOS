import { useEffect, useLayoutEffect, useRef } from "react";

export function isEditableTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  return target.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName);
}

export const isMac = typeof navigator !== "undefined" && /Mac|iPhone|iPad/.test(navigator.platform);
export const modKeyLabel = isMac ? "⌘" : "Ctrl";

interface Hotkey {
  /** Lowercase key, e.g. "k". */
  key: string;
  /** Ctrl on Windows/Linux, Cmd on macOS. */
  mod?: boolean;
  /** Fires only when focus is not in a text field. */
  bare?: boolean;
  handler: () => void;
}

export function useHotkeys(hotkeys: Hotkey[]) {
  const ref = useRef(hotkeys);
  useLayoutEffect(() => {
    ref.current = hotkeys;
  });
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      for (const h of ref.current) {
        if (e.key.toLowerCase() !== h.key) continue;
        const mod = isMac ? e.metaKey : e.ctrlKey;
        if (h.mod && mod && !e.altKey) {
          e.preventDefault();
          h.handler();
          return;
        }
        if (h.bare && !e.metaKey && !e.ctrlKey && !e.altKey && !isEditableTarget(e.target)) {
          e.preventDefault();
          h.handler();
          return;
        }
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
}
