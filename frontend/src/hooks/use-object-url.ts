import { useEffect, useState } from "react";
import { api } from "@/services/api";

interface State {
  key: string | null;
  url: string | null;
  blob: Blob | null;
  error: string | null;
}

/** Fetches a protected file and exposes it as a temporary object URL (revoked on unmount). */
export function useObjectUrl(path: string | null, query?: Record<string, string | boolean>) {
  const key = path ? `${path}?${JSON.stringify(query ?? {})}` : null;
  const [state, setState] = useState<State>({ key: null, url: null, blob: null, error: null });
  useEffect(() => {
    if (!path) return;
    let url: string | null = null;
    let cancelled = false;
    api
      .blob(path, { query })
      .then(({ blob }) => {
        if (cancelled) return;
        url = URL.createObjectURL(blob);
        setState({ key, url, blob, error: null });
      })
      .catch((e: Error) => !cancelled && setState({ key, url: null, blob: null, error: e.message }));
    return () => {
      cancelled = true;
      if (url) URL.revokeObjectURL(url);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);
  const current = state.key === key;
  return { url: current ? state.url : null, blob: current ? state.blob : null, error: current ? state.error : null, loading: Boolean(key) && !current };
}
