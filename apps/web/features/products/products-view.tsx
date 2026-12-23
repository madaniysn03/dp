"use client";

import { ScopedLink } from "@/lib/scope";
import clsx from "clsx";
import { useSearchParams } from "next/navigation";
import { PeriodPicker } from "@/components/app/period-picker";
import { Badge } from "@/components/ui/badge";
import { MoneyText } from "@/components/ui/metric";
import { EmptyBlock, ErrorBlock, LoadingBlock } from "@/components/ui/states";
import { formatMoney, formatPercentFromRatio } from "@/lib/format";
import { REASON_LABEL } from "@/lib/labels";
import { formatDay, periodFromParams, periodQuery } from "@/lib/period";
import type { Metric, Store } from "@/lib/types";
import { useApi } from "@/lib/use-api";

export type ProductSummary = {
  sku: string; orders: number; units_ordered: number; units_delivered: number; units_lost: number; units_lost_unknown: boolean;
  realized_revenue: Metric; costs: Record<string, Metric>; direct_costs: Metric; contribution_before_ads: Metric;
  assigned_ad_spend: string; contribution_after_assigned_ads: Metric; delivery_rate_closed: Metric; alerts: string[];
};
type ProductItem = {
  id: string; sku: string; name: string | null; variant: string | null; current_unit_cost: string | null; active: boolean;
  lines_missing_cost: number; summary: ProductSummary | null;
};
type ProductList = { items: ProductItem[]; unallocated_ad_spend: string; reconciled_store_contribution: Metric; ad_coverage: string };

export const ALERT_LABEL: Record<string, string> = {
  INCOMPLETE_PROFITABILITY: "Incomplet",
  MISSING_PRODUCT_COST: "Coût manquant",
  NEGATIVE_CONTRIBUTION: "Contribution négative",
};

export function ProductsView({ store }: { store: Store }) {
  const params = useSearchParams();
  const period = periodFromParams(params, store.timezone);
  const { data, stale, error, loading, reload } = useApi<ProductList>(`/stores/${store.id}/products?${periodQuery(period)}`);
  const d = data ?? stale;
  const q = periodQuery(period);
  const rows = d ? [...d.items].sort((a, b) => (b.summary?.orders ?? 0) - (a.summary?.orders ?? 0) || a.sku.localeCompare(b.sku)) : [];
  return (
    <div className="mx-auto flex max-w-7xl flex-col gap-5">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold">Produits</h1>
          <p className="mt-1 text-sm text-ink-muted">Rentabilité par SKU des commandes créées du {formatDay(period.start)} au {formatDay(period.end)}.</p>
        </div>
        <PeriodPicker timeZone={store.timezone} />
      </header>
      {error && <ErrorBlock message={error} onRetry={reload} />}
      {!d && !error && <LoadingBlock label="Chargement des produits" rows={5} />}
      {d && d.items.length === 0 && (
        <EmptyBlock title="Aucun produit pour l'instant.">
          <ScopedLink href="/app/imports" className="font-medium text-accent hover:underline">Importez vos coûts produits ou vos commandes</ScopedLink>.
        </EmptyBlock>
      )}
      {d && d.items.length > 0 && (
        <div className={clsx("flex flex-col gap-3", loading && "opacity-60")} aria-busy={loading}>
          <p className="text-sm text-ink-soft">
            Publicité non allouée à un produit : <MoneyText value={d.unallocated_ad_spend} /> (comptée une seule fois, au niveau boutique).{" "}
            {d.reconciled_store_contribution.value !== null
              ? <>Contrôle : Σ produits − pub non allouée = <MoneyText value={d.reconciled_store_contribution.value} signed /></>
              : <span className="text-ink-muted">Rapprochement indisponible : {REASON_LABEL[d.reconciled_store_contribution.reason ?? ""] ?? "données incomplètes"}.</span>}
          </p>
          <div role="region" aria-label="Produits (défilement horizontal)" tabIndex={0} className="overflow-x-auto rounded-[--radius-card] border border-line bg-surface">
            <table className="w-full min-w-[900px] text-sm">
              <caption className="sr-only">Rentabilité par produit</caption>
              <thead className="bg-canvas text-left text-xs text-ink-muted">
                <tr>
                  <th scope="col" className="px-3 py-2 font-medium">Produit</th>
                  <th scope="col" className="px-3 py-2 text-right font-medium">Coût actuel</th>
                  <th scope="col" className="px-3 py-2 text-right font-medium">Commandes</th>
                  <th scope="col" className="px-3 py-2 text-right font-medium">Livraison</th>
                  <th scope="col" className="px-3 py-2 text-right font-medium">CA réalisé</th>
                  <th scope="col" className="px-3 py-2 text-right font-medium">Contribution avant pub</th>
                  <th scope="col" className="px-3 py-2 text-right font-medium">Pub affectée</th>
                  <th scope="col" className="px-3 py-2 text-right font-medium">Après pub affectée</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((p) => {
                  const s = p.summary;
                  return (
                    <tr key={p.id} className="border-t border-line align-top">
                      <td className="px-3 py-2">
                        <ScopedLink href={`/app/products/${p.id}?${q}`} className="font-medium text-accent hover:underline">{p.sku}</ScopedLink>
                        {(p.name || p.variant) && <span className="block text-xs text-ink-muted">{[p.name, p.variant].filter(Boolean).join(" · ")}</span>}
                        <span className="mt-1 flex flex-wrap gap-1">
                          {p.lines_missing_cost > 0 && <Badge tone="warning">{p.lines_missing_cost} ligne{p.lines_missing_cost > 1 ? "s" : ""} sans coût</Badge>}
                          {s?.alerts.filter((a) => a !== "MISSING_PRODUCT_COST").map((a) => <Badge key={a} tone={a === "NEGATIVE_CONTRIBUTION" ? "negative" : "warning"}>{ALERT_LABEL[a] ?? a}</Badge>)}
                        </span>
                      </td>
                      <td className="px-3 py-2 text-right"><MoneyText value={p.current_unit_cost} /></td>
                      <td className="tabular px-3 py-2 text-right">{s?.orders ?? 0}</td>
                      <td className="tabular px-3 py-2 text-right">{s ? formatPercentFromRatio(s.delivery_rate_closed.value) : "—"}</td>
                      <td className="px-3 py-2 text-right"><MoneyText value={s?.realized_revenue.value ?? null} /></td>
                      <td className="px-3 py-2 text-right">
                        <MoneyText value={s?.contribution_before_ads.value ?? null} signed />
                        {s && s.contribution_before_ads.value === null && s.contribution_before_ads.known_subtotal !== null && (
                          <span className="block text-xs text-ink-muted">partiel {formatMoney(s.contribution_before_ads.known_subtotal)}</span>
                        )}
                      </td>
                      <td className="px-3 py-2 text-right"><MoneyText value={s?.assigned_ad_spend ?? null} /></td>
                      <td className="px-3 py-2 text-right"><MoneyText value={s?.contribution_after_assigned_ads.value ?? null} signed /></td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
