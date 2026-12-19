import { useAuthStore } from "@/stores/auth";
import type { ApiErrorBody, TokenResponse } from "@/types/api";

export const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "/api/v1";

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly fieldErrors: Record<string, string>;

  constructor(status: number, body: Partial<ApiErrorBody> | null) {
    super(body?.error?.message ?? `Request failed (${status})`);
    this.status = status;
    this.code = body?.error?.code ?? "unknown";
    this.fieldErrors = {};
    for (const d of body?.error?.details ?? []) {
      const field = d.loc[d.loc.length - 1];
      if (typeof field === "string") this.fieldErrors[field] = d.msg.replace(/^Value error, /, "");
    }
  }
}

type Json = Record<string, unknown> | unknown[];

interface RequestOptions {
  method?: "GET" | "POST" | "PATCH" | "PUT" | "DELETE";
  body?: Json;
  query?: Record<string, string | number | boolean | string[] | undefined | null>;
  signal?: AbortSignal;
  auth?: boolean;
}

function buildUrl(path: string, query?: RequestOptions["query"]) {
  const url = new URL(API_BASE + path, window.location.origin);
  for (const [k, v] of Object.entries(query ?? {})) {
    if (v === undefined || v === null) continue;
    if (Array.isArray(v)) v.forEach((x) => url.searchParams.append(k, x));
    else url.searchParams.set(k, String(v));
  }
  return url.toString();
}

async function parse(res: Response): Promise<unknown> {
  if (res.status === 204) return null;
  const text = await res.text();
  return text ? (JSON.parse(text) as unknown) : null;
}

let refreshing: Promise<boolean> | null = null;

/** Exchanges the refresh cookie for a new access token. Concurrent callers share one request. */
export function refreshSession(): Promise<boolean> {
  refreshing ??= (async () => {
    try {
      const res = await fetch(buildUrl("/auth/refresh"), { method: "POST", credentials: "include" });
      if (!res.ok) {
        useAuthStore.getState().clear();
        return false;
      }
      const data = (await res.json()) as TokenResponse;
      useAuthStore.getState().setSession(data.access_token, data.user);
      return true;
    } catch {
      useAuthStore.getState().clear();
      return false;
    } finally {
      setTimeout(() => (refreshing = null), 0);
    }
  })();
  return refreshing;
}

export async function apiRequest<T>(path: string, opts: RequestOptions = {}): Promise<T> {
  const { method = "GET", body, query, signal, auth = true } = opts;
  const send = () => {
    const headers: Record<string, string> = { Accept: "application/json" };
    if (body !== undefined) headers["Content-Type"] = "application/json";
    const token = useAuthStore.getState().accessToken;
    if (auth && token) headers.Authorization = `Bearer ${token}`;
    return fetch(buildUrl(path, query), {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      credentials: "include",
      signal,
    });
  };

  let res = await send();
  if (res.status === 401 && auth && (await refreshSession())) {
    res = await send();
  }
  const data = await parse(res);
  if (!res.ok) throw new ApiError(res.status, data as ApiErrorBody | null);
  return data as T;
}

/** Sends a request with the access token, retrying once after a token refresh. */
async function authedFetch(path: string, init: RequestInit, query?: RequestOptions["query"]): Promise<Response> {
  const send = () => {
    const headers = new Headers(init.headers);
    const token = useAuthStore.getState().accessToken;
    if (token) headers.set("Authorization", `Bearer ${token}`);
    return fetch(buildUrl(path, query), { ...init, headers, credentials: "include" });
  };
  let res = await send();
  if (res.status === 401 && (await refreshSession())) res = await send();
  return res;
}

async function ensureOk(res: Response): Promise<Response> {
  if (res.ok) return res;
  let body: ApiErrorBody | null = null;
  try {
    body = (await res.json()) as ApiErrorBody;
  } catch {
    body = null;
  }
  throw new ApiError(res.status, body);
}

/** Multipart upload (documents, tools, restore). */
async function upload<T>(path: string, form: FormData): Promise<T> {
  const res = await ensureOk(await authedFetch(path, { method: "POST", body: form, headers: { Accept: "application/json" } }));
  return (await parse(res)) as T;
}

/** Downloads a protected file as a Blob (files are never served from public URLs). */
async function blob(path: string, init: { method?: "GET" | "POST"; form?: FormData; query?: RequestOptions["query"] } = {}): Promise<{ blob: Blob; filename: string | null }> {
  const res = await ensureOk(await authedFetch(path, { method: init.method ?? "GET", body: init.form }, init.query));
  const disposition = res.headers.get("content-disposition") ?? "";
  const match = /filename\*=UTF-8''([^;]+)|filename="([^"]+)"/i.exec(disposition);
  const filename = match ? decodeURIComponent(match[1] ?? match[2] ?? "") : null;
  return { blob: await res.blob(), filename };
}

export interface StreamEvent {
  type: "delta" | "done" | "error";
  text?: string;
  message?: unknown;
  code?: string;
}

/** POSTs JSON and reads a Server-Sent Events response, calling `onEvent` per event. */
async function stream(path: string, body: Json, onEvent: (e: StreamEvent) => void, signal?: AbortSignal): Promise<void> {
  const res = await authedFetch(path, {
    method: "POST",
    body: JSON.stringify(body),
    headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
    signal,
  });
  if (!res.ok || !res.body) {
    await ensureOk(res);
    return;
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let idx;
    while ((idx = buffer.indexOf("\n\n")) >= 0) {
      const chunk = buffer.slice(0, idx);
      buffer = buffer.slice(idx + 2);
      for (const line of chunk.split("\n")) {
        if (line.startsWith("data:")) onEvent(JSON.parse(line.slice(5).trim()) as StreamEvent);
      }
    }
  }
}

/** Triggers a browser download for a Blob. */
export function saveBlob(data: Blob, filename: string) {
  const url = URL.createObjectURL(data);
  const a = Object.assign(document.createElement("a"), { href: url, download: filename });
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export const api = {
  get: <T>(path: string, query?: RequestOptions["query"], signal?: AbortSignal) => apiRequest<T>(path, { query, signal }),
  post: <T>(path: string, body?: Json, auth = true) => apiRequest<T>(path, { method: "POST", body, auth }),
  patch: <T>(path: string, body: Json) => apiRequest<T>(path, { method: "PATCH", body }),
  delete: (path: string, query?: RequestOptions["query"], body?: Json) => apiRequest<null>(path, { method: "DELETE", query, body }),
  upload,
  blob,
  stream,
};
