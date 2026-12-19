import { useQuery } from "@tanstack/react-query";
import { api } from "@/services/api";
import type { AIStatus, Capabilities } from "@/types/api";

export function useCapabilities() {
  return useQuery({ queryKey: ["capabilities"], queryFn: () => api.get<Capabilities>("/system/capabilities"), staleTime: 5 * 60_000 });
}

export function useAIStatus() {
  return useQuery({ queryKey: ["ai-status"], queryFn: () => api.get<AIStatus>("/ai/status"), staleTime: 60_000 });
}
