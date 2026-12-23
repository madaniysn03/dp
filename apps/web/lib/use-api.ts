"use client";

import { useCallback, useEffect, useState } from "react";
import { api, ApiError } from "./api";
import { useScope } from "./scope";

/** Chargement d'une ressource API ; path=null ⇒ rien à charger. Les états sont posés dans les callbacks. */
export function useApi<T>(path: string | null) {
  const [state, setState] = useState<{ path: string | null; data: T | null; error: string | null }>({
    path: null,
    data: null,
    error: null,
  });
  const [nonce, setNonce] = useState(0);
  const { publicDemo } = useScope();

  useEffect(() => {
    if (!path) return;
    const ctrl = new AbortController();
    api<T>(path, { signal: ctrl.signal, publicDemo }).then(
      (data) => setState({ path, data, error: null }),
      (e: unknown) => {
        if (ctrl.signal.aborted) return;
        setState({ path, data: null, error: e instanceof ApiError ? e.message : "Erreur inattendue. Réessayez." });
      },
    );
    return () => ctrl.abort();
  }, [path, nonce, publicDemo]);

  const reload = useCallback(() => setNonce((n) => n + 1), []);
  const fresh = state.path === path;
  return {
    data: fresh ? state.data : null,
    // Données précédentes conservées pendant un rechargement (évite le clignotement)
    stale: !fresh ? state.data : null,
    error: fresh ? state.error : null,
    loading: Boolean(path) && !fresh,
    reload,
  };
}
