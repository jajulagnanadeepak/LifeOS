import { useEffect, useState } from "react";
import { api } from "@/services/api";

/** Fetches a protected file and exposes it as a temporary object URL (revoked on unmount). */
export function useObjectUrl(path: string | null, query?: Record<string, string | boolean>) {
  const [state, setState] = useState<{ url: string | null; blob: Blob | null; error: string | null; loading: boolean }>({ url: null, blob: null, error: null, loading: false });
  const key = path ? `${path}?${JSON.stringify(query ?? {})}` : null;
  useEffect(() => {
    if (!path) return;
    let url: string | null = null;
    let cancelled = false;
    setState({ url: null, blob: null, error: null, loading: true });
    api
      .blob(path, { query })
      .then(({ blob }) => {
        if (cancelled) return;
        url = URL.createObjectURL(blob);
        setState({ url, blob, error: null, loading: false });
      })
      .catch((e: Error) => !cancelled && setState({ url: null, blob: null, error: e.message, loading: false }));
    return () => {
      cancelled = true;
      if (url) URL.revokeObjectURL(url);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);
  return state;
}
