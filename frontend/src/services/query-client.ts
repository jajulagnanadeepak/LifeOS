import { QueryClient } from "@tanstack/react-query";
import { ApiError } from "./api";

export function createQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 30_000,
        refetchOnWindowFocus: true,
        retry: (count, err) => !(err instanceof ApiError && err.status < 500) && count < 2,
      },
      mutations: { retry: false },
    },
  });
}

/** Query keys in one place so invalidation stays consistent. */
export const qk = {
  me: ["me"] as const,
  preferences: ["preferences"] as const,
  settings: ["settings"] as const,
  sessions: ["sessions"] as const,
  dashboard: ["dashboard"] as const,
  tasks: (view?: string) => (view ? (["tasks", view] as const) : (["tasks"] as const)),
  notes: (kind?: string) => (kind ? (["notes", kind] as const) : (["notes"] as const)),
  reminders: (view?: string) => (view ? (["reminders", view] as const) : (["reminders"] as const)),
  expenses: ["expenses"] as const,
  notifications: ["notifications"] as const,
  search: (q: string) => ["search", q] as const,
  aiStatus: ["ai-status"] as const,
};
