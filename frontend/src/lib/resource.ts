/** A tiny factory for owner-scoped REST resources: list/create/update/delete hooks with
 *  consistent cache invalidation and error toasts. */
import { useMutation, useQuery, useQueryClient, type QueryKey } from "@tanstack/react-query";
import { toast } from "sonner";
import { api } from "@/services/api";
import type { Page } from "@/types/api";

type Query = Record<string, string | number | boolean | string[] | undefined | null>;
type Json = Record<string, unknown>;

/** Data that summarises other records and should refresh after any change. */
export const DERIVED_KEYS: QueryKey[] = [["dashboard"], ["search"], ["briefing"], ["task-overview"]];

export function useInvalidate() {
  const qc = useQueryClient();
  return (...keys: QueryKey[]) => {
    for (const k of [...keys, ...DERIVED_KEYS]) void qc.invalidateQueries({ queryKey: k });
  };
}

interface ResourceOptions {
  /** "page" for Page<T> responses, "array" for plain lists. */
  list?: "page" | "array";
  label: string;
  /** Extra query keys to refresh after a change. */
  related?: QueryKey[];
}

export function makeResource<T extends { id: string }>(path: string, key: string, opts: ResourceOptions) {
  const keys = { all: [key] as const, list: (q?: Query) => [key, "list", q ?? {}] as const, one: (id: string) => [key, "one", id] as const };
  const listKind = opts.list ?? "page";

  function useList(query?: Query, enabled = true) {
    return useQuery({
      queryKey: keys.list(query),
      queryFn: async () => {
        if (listKind === "array") {
          const items = await api.get<T[]>(path, query);
          return { items, total: items.length, limit: items.length, offset: 0 } satisfies Page<T>;
        }
        return api.get<Page<T>>(path, { limit: 100, ...query });
      },
      enabled,
    });
  }

  function useOne(id: string | null | undefined) {
    return useQuery({ queryKey: keys.one(id ?? ""), queryFn: () => api.get<T>(`${path}/${id}`), enabled: Boolean(id) });
  }

  function useCreate({ silent = false } = {}) {
    const invalidate = useInvalidate();
    return useMutation({
      mutationFn: (input: Json) => api.post<T>(path, input),
      onSuccess: () => {
        invalidate(keys.all, ...(opts.related ?? []));
        if (!silent) toast.success(`${opts.label} saved`);
      },
      onError: (e) => toast.error(e.message),
    });
  }

  function useUpdate({ silent = true } = {}) {
    const invalidate = useInvalidate();
    return useMutation({
      mutationFn: ({ id, ...patch }: Json & { id: string }) => api.patch<T>(`${path}/${id}`, patch),
      onSuccess: () => {
        invalidate(keys.all, ...(opts.related ?? []));
        if (!silent) toast.success(`${opts.label} updated`);
      },
      onError: (e) => toast.error(e.message),
    });
  }

  function useRemove() {
    const invalidate = useInvalidate();
    return useMutation({
      mutationFn: (id: string) => api.delete(`${path}/${id}`),
      onSuccess: () => {
        invalidate(keys.all, ...(opts.related ?? []));
        toast.success(`${opts.label} deleted`);
      },
      onError: (e) => toast.error(e.message),
    });
  }

  return { path, keys, useList, useOne, useCreate, useUpdate, useRemove };
}

/** Removes empty strings so optional fields are sent as absent rather than "". */
export function clean<T extends Record<string, unknown>>(values: T): Partial<T> {
  const out: Record<string, unknown> = {};
  for (const [k, v] of Object.entries(values)) {
    if (v === "" || v === undefined) continue;
    out[k] = v;
  }
  return out as Partial<T>;
}

/** Like `clean`, but sends `null` for cleared fields (for PATCH requests). */
export function nullify<T extends Record<string, unknown>>(values: T): T {
  const out: Record<string, unknown> = {};
  for (const [k, v] of Object.entries(values)) out[k] = v === "" ? null : v;
  return out as T;
}
