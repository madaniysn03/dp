"use client";

import { ArrowRight } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { KpiTile } from "@/components/ui/metric";
import { DailyChart } from "@/features/dashboard/daily-chart";
import { api } from "@/lib/api";
import { formatDay } from "@/lib/period";
import type { Metric, Store } from "@/lib/types";

type Info = { store: Store; range: { start: string | null; end: string | null } };
type Dash = { summary: Record<string, Metric>; series: Parameters<typeof DailyChart>[0]["points"] };

/** Aperçu du vrai tableau de bord, calculé par l'API sur le jeu FICTIF de la démonstration publique. */
export function DemoPreview() {
  const [state, setState] = useState<{ info: Info; dash: Dash } | "error" | null>(null);
  useEffect(() => {
    (async () => {
      const info = await api<Info>("", { publicDemo: true });
      if (!info.range.start || !info.range.end) throw new Error("vide");
      const dash = await api<Dash>(`/stores/${info.store.id}/dashboard?start=${info.range.start}&end=${info.range.end}&compare=false`, { publicDemo: true });
      setState({ info, dash });
    })().catch(() => setState("error"));
  }, []);

  return (
    <figure className="overflow-hidden rounded-2xl border border-line bg-surface shadow-[0_12px_40px_-12px_rgb(23_32_51/0.18)]">
      <figcaption className="flex flex-wrap items-center justify-between gap-2 border-b border-line bg-canvas px-4 py-2 text-xs text-ink-muted">
        <span><strong className="text-ink">Vue d&apos;ensemble</strong> · boutique fictive</span>
        <span className="rounded bg-warning-soft px-2 py-0.5 font-medium text-warning">Données fictives</span>
      </figcaption>
      <div className="p-4 sm:p-5">
        {state === null && <div className="h-64 animate-pulse rounded-lg bg-canvas" aria-label="Chargement de l'aperçu" />}
        {state === "error" && (
          <p className="flex h-64 items-center justify-center text-center text-sm text-ink-muted">
            Aperçu indisponible pour le moment. <Link href="/demo" className="ml-1 text-accent hover:underline">Ouvrir la démo</Link>
          </p>
        )}
        {state && state !== "error" && (
          <div className="flex flex-col gap-4">
            <p className="text-xs text-ink-muted">Commandes du {formatDay(state.info.range.start!)} au {formatDay(state.info.range.end!)}</p>
            <dl className="grid grid-cols-2 gap-3">
              <KpiTile label="CA net réalisé" metric={state.dash.summary.realized_revenue} />
              <KpiTile label="Contribution après publicité" metric={state.dash.summary.contribution_after_ads} signed />
              <KpiTile label="Taux de refus (clôturées)" metric={state.dash.summary.refusal_rate_closed} kind="ratio" />
              <KpiTile label="Dépenses publicitaires" metric={state.dash.summary.ad_spend} />
            </dl>
            <div className="hidden sm:block"><DailyChart points={state.dash.series} /></div>
            <Link href="/demo" className="inline-flex items-center gap-1 self-start text-sm font-medium text-accent hover:underline">
              Explorer la démo complète <ArrowRight className="size-4" aria-hidden />
            </Link>
          </div>
        )}
      </div>
    </figure>
  );
}
