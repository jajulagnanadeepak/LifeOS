import { useEffect, useSyncExternalStore } from "react";
import { create } from "zustand";
import { persist } from "zustand/middleware";
import type { ThemePreference } from "@/types/api";

interface ThemeState {
  theme: ThemePreference;
  setTheme: (theme: ThemePreference) => void;
}

export const useThemeStore = create<ThemeState>()(
  persist((set) => ({ theme: "system", setTheme: (theme) => set({ theme }) }), { name: "lifeos-theme" }),
);

const query = "(prefers-color-scheme: dark)";

function subscribeSystem(cb: () => void) {
  const mql = window.matchMedia(query);
  mql.addEventListener("change", cb);
  return () => mql.removeEventListener("change", cb);
}

function systemIsDark() {
  return window.matchMedia(query).matches;
}

export function useResolvedTheme(): "light" | "dark" {
  const theme = useThemeStore((s) => s.theme);
  const sysDark = useSyncExternalStore(subscribeSystem, systemIsDark, () => false);
  return theme === "system" ? (sysDark ? "dark" : "light") : theme;
}

/** Keeps the <html> class in sync with the resolved theme. Mount once. */
export function useApplyTheme() {
  const resolved = useResolvedTheme();
  useEffect(() => {
    const root = document.documentElement;
    root.classList.toggle("dark", resolved === "dark");
    root.style.colorScheme = resolved;
  }, [resolved]);
}
