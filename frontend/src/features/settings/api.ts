import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { api } from "@/services/api";
import { qk } from "@/services/query-client";
import { useAuthStore } from "@/stores/auth";
import type { Preferences, Session, Settings, User } from "@/types/api";

export function usePreferences() {
  return useQuery({ queryKey: qk.preferences, queryFn: () => api.get<Preferences>("/users/me/preferences") });
}

export function useUpdatePreferences({ silent = false } = {}) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (patch: Partial<Preferences>) => api.patch<Preferences>("/users/me/preferences", patch),
    onSuccess: (data) => {
      qc.setQueryData(qk.preferences, data);
      void qc.invalidateQueries({ queryKey: qk.dashboard });
      if (!silent) toast.success("Preferences saved");
    },
    onError: (e) => toast.error(e.message),
  });
}

export function useAccountSettings() {
  return useQuery({ queryKey: qk.settings, queryFn: () => api.get<Settings>("/users/me/settings") });
}

export function useUpdateAccountSettings() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (patch: Partial<Settings>) => api.patch<Settings>("/users/me/settings", patch),
    onSuccess: (data) => {
      qc.setQueryData(qk.settings, data);
      toast.success("Settings saved");
    },
    onError: (e) => toast.error(e.message),
  });
}

export function useUpdateProfile() {
  const setUser = useAuthStore((s) => s.setUser);
  return useMutation({
    mutationFn: (patch: Partial<Pick<User, "full_name">>) => api.patch<User>("/users/me", patch),
    onSuccess: (user) => {
      setUser(user);
      toast.success("Profile updated");
    },
    onError: (e) => toast.error(e.message),
  });
}

export function useSessions() {
  return useQuery({ queryKey: qk.sessions, queryFn: () => api.get<Session[]>("/auth/sessions") });
}

export function useRevokeSession() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api.delete(`/auth/sessions/${id}`),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: qk.sessions });
      toast.success("Session signed out");
    },
    onError: (e) => toast.error(e.message),
  });
}

export function useChangePassword() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { current_password: string; new_password: string }) => api.post<{ message: string }>("/auth/change-password", body),
    onSuccess: (r) => {
      toast.success(r.message);
      void qc.invalidateQueries({ queryKey: qk.sessions });
    },
  });
}
