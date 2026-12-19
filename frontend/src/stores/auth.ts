import { create } from "zustand";
import type { User } from "@/types/api";

type Status = "unknown" | "authenticated" | "anonymous";

interface AuthState {
  status: Status;
  accessToken: string | null;
  user: User | null;
  setSession: (token: string, user: User) => void;
  setUser: (user: User) => void;
  clear: () => void;
}

/** The access token lives only in memory; the refresh token is an httpOnly cookie. */
export const useAuthStore = create<AuthState>()((set) => ({
  status: "unknown",
  accessToken: null,
  user: null,
  setSession: (accessToken, user) => set({ accessToken, user, status: "authenticated" }),
  setUser: (user) => set({ user }),
  clear: () => set({ accessToken: null, user: null, status: "anonymous" }),
}));
