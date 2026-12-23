"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useMe } from "@/components/app/me-context";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { api, ApiError } from "@/lib/api";
import { ImportHistory } from "./import-history";
import { ImportWizard } from "./import-wizard";
import type { Batch } from "./types";

export function ImportsView() {
  // Boutique affichée (réelle ou démonstration privée) : un import ne vise jamais une autre boutique que celle à l'écran.
  const { activeStore: store } = useMe();
  const [batches, setBatches] = useState<Batch[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    if (!store) return;
    api<Batch[]>(`/stores/${store.id}/imports`).then(
      (b) => {
        setError(null);
        setBatches(b);
      },
      (e: unknown) => setError(e instanceof ApiError ? e.message : "Erreur inattendue."),
    );
  }, [store]);

  useEffect(() => {
    load();
  }, [load]);

  if (!store) {
    return (
      <div className="mx-auto flex max-w-6xl flex-col gap-4">
        <h1 className="text-xl font-semibold">Imports</h1>
        <Alert variant="info" title="Créez d'abord votre boutique">
          <Link href="/onboarding" className="font-medium text-accent hover:underline">Créer ma boutique ou ouvrir la démonstration</Link>
        </Alert>
      </div>
    );
  }
  return (
    <div className="mx-auto flex max-w-6xl flex-col gap-8">
      <header>
        <h1 className="text-xl font-semibold">Imports</h1>
        <p className="mt-1 text-sm text-ink-soft">Destination : <strong>{store.name}</strong>{store.is_demo ? " (démonstration, remise à zéro possible)" : ""}.</p>
        <p className="mt-1 text-sm text-ink-muted">
          Ordre conseillé : commandes → coûts produits → livraison → publicité → versements. Chaque import est prévisualisé avant validation et peut être relancé sans créer de doublon.
        </p>
      </header>
      <ImportWizard key={store.id} storeId={store.id} onCommitted={load} />
      <section aria-labelledby="history-title" className="flex flex-col gap-3">
        <h2 id="history-title" className="text-base font-semibold">Historique</h2>
        {error && <Alert variant="error" action={<Button variant="secondary" onClick={load}>Réessayer</Button>}>{error}</Alert>}
        {!error && batches === null && (
          <div className="flex flex-col gap-2" role="status" aria-label="Chargement de l'historique">
            {[0, 1, 2].map((i) => <div key={i} className="h-10 animate-pulse rounded-lg bg-line/60" />)}
          </div>
        )}
        {batches && <ImportHistory storeId={store.id} batches={batches} />}
      </section>
    </div>
  );
}
