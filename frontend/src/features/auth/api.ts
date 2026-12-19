import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router";
import { api } from "@/services/api";
import { useAuthStore } from "@/stores/auth";
import type { TokenResponse } from "@/types/api";

export interface LoginInput {
  email: string;
  password: string;
}
export interface RegisterInput extends LoginInput {
  full_name: string;
  timezone: string;
}

export function useLogin() {
  const setSession = useAuthStore((s) => s.setSession);
  return useMutation({
    mutationFn: (input: LoginInput) => api.post<TokenResponse>("/auth/login", { ...input }, false),
    onSuccess: (data) => setSession(data.access_token, data.user),
  });
}

export function useRegister() {
  const setSession = useAuthStore((s) => s.setSession);
  return useMutation({
    mutationFn: (input: RegisterInput) => api.post<TokenResponse>("/auth/register", { ...input }, false),
    onSuccess: (data) => setSession(data.access_token, data.user),
  });
}

export function useLogout() {
  const clear = useAuthStore((s) => s.clear);
  const qc = useQueryClient();
  const navigate = useNavigate();
  return useMutation({
    mutationFn: () => api.post<{ message: string }>("/auth/logout", undefined, false),
    onSettled: () => {
      clear();
      qc.clear();
      void navigate("/login", { replace: true });
    },
  });
}
