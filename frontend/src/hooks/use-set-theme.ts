import { Monitor, Moon, Sun } from "lucide-react";
import { useUpdatePreferences } from "@/features/settings/api";
import { useAuthStore } from "@/stores/auth";
import { useThemeStore } from "@/stores/theme";
import type { ThemePreference } from "@/types/api";

export const THEME_OPTIONS: { value: ThemePreference; label: string; icon: typeof Sun }[] = [
  { value: "light", label: "Light", icon: Sun },
  { value: "dark", label: "Dark", icon: Moon },
  { value: "system", label: "System", icon: Monitor },
];

/** Changes the theme on this device and, when signed in, saves it to the account. */
export function useSetTheme() {
  const setTheme = useThemeStore((s) => s.setTheme);
  const signedIn = useAuthStore((s) => s.status === "authenticated");
  const update = useUpdatePreferences({ silent: true });
  return (theme: ThemePreference) => {
    setTheme(theme);
    if (signedIn) update.mutate({ theme });
  };
}
