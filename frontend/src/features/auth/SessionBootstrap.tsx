import { useEffect, useRef, type ReactNode } from "react";
import { usePreferences } from "@/features/settings/api";
import { refreshSession } from "@/services/api";
import { useAuthStore } from "@/stores/auth";
import { useThemeStore } from "@/stores/theme";

/** Restores the session from the refresh cookie on first load. */
export function SessionBootstrap({ children }: { children: ReactNode }) {
  const started = useRef(false);
  useEffect(() => {
    if (started.current) return;
    started.current = true;
    void refreshSession();
  }, []);
  return (
    <>
      {children}
      <PreferenceSync />
    </>
  );
}

/** When signed in, applies the theme saved on the account once per session. */
function PreferenceSync() {
  const authed = useAuthStore((s) => s.status === "authenticated");
  return authed ? <ApplyAccountTheme /> : null;
}

function ApplyAccountTheme() {
  const prefs = usePreferences();
  const applied = useRef(false);
  useEffect(() => {
    if (prefs.data && !applied.current) {
      applied.current = true;
      useThemeStore.getState().setTheme(prefs.data.theme);
    }
  }, [prefs.data]);
  return null;
}
