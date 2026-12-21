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

export function PrivateArea({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const { session, loading, signOut } = useAuth();
  const [me, setMe] = useState<Me | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Chargement du profil : les setState ont lieu dans les callbacks de la promesse.
  const fetchMe = useCallback(
    () =>
      api<Me>("/me").then(
        (data) => {
          setError(null);
          setMe(data);
        },
        async (e: unknown) => {
          if (e instanceof ApiError && e.status === 401) {
            await signOut();
            router.replace("/login");
            return;
          }
          setError(e instanceof ApiError ? e.message : "Erreur inattendue.");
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
  const realStore = me.stores.find((s) => !s.is_demo);
  return (
    <MeContext.Provider value={{ me, reload: fetchMe }}>
      <AppShell email={me.email} storeName={realStore?.name}>
        {children}
      </AppShell>
    </MeContext.Provider>
  );
}
