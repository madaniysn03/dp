"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { AppShell } from "@/components/app/app-shell";
import { useAuth } from "@/components/app/auth-provider";
import { MeContext } from "@/components/app/me-context";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { api, ApiError } from "@/lib/api";
import type { Me } from "@/lib/types";

const ACTIVE_KEY = "cod.activeStoreId";

function readActive(): string | null {
  try {
    return window.localStorage.getItem(ACTIVE_KEY);
  } catch {
    return null;
  }
}

/** Espace connecté. `bare` : sans barre latérale (onboarding). */
export function PrivateArea({ children, bare = false }: { children: React.ReactNode; bare?: boolean }) {
  const router = useRouter();
  const { session, loading, signOut } = useAuth();
  const [me, setMe] = useState<Me | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [activeId, setActiveId] = useState<string | null>(() => (typeof window === "undefined" ? null : readActive()));
  const setActiveStoreId = useCallback((id: string) => {
    setActiveId(id);
    try {
      window.localStorage.setItem(ACTIVE_KEY, id);
    } catch {
      /* stockage indisponible : choix conservé pour la session */
    }
  }, []);

  // Chargement du profil : les setState ont lieu dans les callbacks de la promesse.
  const fetchMe = useCallback(
    () =>
      api<Me>("/me").then(
        (data): Me | null => {
          setError(null);
          setMe(data);
          return data;
        },
        async (e: unknown) => {
          if (e instanceof ApiError && e.status === 401) {
            await signOut();
            router.replace("/login");
            return null;
          }
          setError(e instanceof ApiError ? e.message : "Erreur inattendue.");
          return null;
        },
      ),
    [router, signOut],
  );

  useEffect(() => {
    if (loading) return;
    if (!session) router.replace("/login");
    else fetchMe();
  }, [loading, session, router, fetchMe]);

  if (error) {
    return (
      <main className="mx-auto max-w-md p-8">
        <Alert variant="error" title="Impossible de charger votre espace" action={<Button variant="secondary" onClick={() => { setError(null); void fetchMe(); }}>Réessayer</Button>}>
          {error}
        </Alert>
      </main>
    );
  }
  if (!me) {
    return (
      <div className="flex min-h-screen items-center justify-center" role="status" aria-live="polite">
        <span className="text-sm text-ink-muted">Chargement de votre espace…</span>
      </div>
    );
  }
  const activeStore = me.stores.find((s) => s.id === activeId) ?? me.stores.find((s) => !s.is_demo) ?? me.stores[0];
  return (
    <MeContext.Provider value={{ me, reload: fetchMe, activeStore, setActiveStoreId }}>
      {bare ? children : <AppShell email={me.email}>{children}</AppShell>}
    </MeContext.Provider>
  );
}
