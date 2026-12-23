"use client";

import { config } from "@/lib/config";
import { ScopedLink, useScope } from "@/lib/scope";
import { useSearchParams } from "next/navigation";
import { useState } from "react";
import { PeriodPicker } from "@/components/app/period-picker";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { KpiTile, MoneyText } from "@/components/ui/metric";
import { ErrorBlock, LoadingBlock } from "@/components/ui/states";
import { api, ApiError } from "@/lib/api";
import { formatMoney } from "@/lib/format";
import { COST_LABEL, STATUS_LABEL } from "@/lib/labels";
import { formatDay, periodFromParams, periodQuery } from "@/lib/period";
import type { Metric, Store } from "@/lib/types";
import { useApi } from "@/lib/use-api";
import { DailyChart, type DailyPoint } from "./daily-chart";

type Summary = {
  orders_created: number;
  status_counts: Record<string, number>;
  potential_revenue: string;
  realized_revenue: Metric;
  costs: Record<string, Metric>;
  direct_costs: Metric;
  contribution_before_ads: Metric;
  ad_spend: Metric;
  contribution_after_ads: Metric;
  contribution_rate: Metric;
  delivery_rate_closed: Metric;
  refusal_rate_closed: Metric;
  return_rate_after_delivery: Metric;
  average_realized_basket: Metric;
  ad_cost_per_delivered_order: Metric;
  revenue_to_ad_ratio: Metric;
  refused_returned_cost_total: Metric;
  incomplete_orders: number;
  unknown_status_count: number;
  missing_product_cost_orders: number;
  warnings: string[];
};

type ProductRank = { sku: string; orders: number; contribution_before_ads: Metric; alerts: string[] };

type Dashboard = {
  period: { start: string; end: string; days: number };
  summary: Summary;
  invalid_orders: number;
  ad_coverage: { state: "CONFIRMED_COMPLETE" | "CONFIRMED_NONE" | "UNCONFIRMED"; confirmations: { id: string; start: string; end: string; status: string }[] };
  break_even: { computable: boolean; max_ad_budget: string | null; min_revenue_to_ad_ratio: string | null; message: string };
  series: DailyPoint[];
  products_worst: ProductRank[];
  products_best: ProductRank[];
  data_state: { last_import: Record<string, string | null>; stale_shipments: number; stale_shipment_days: number; lines_missing_cost: number; orders_total: number };
  previous?: { period: { start: string; end: string }; summary: Record<string, Metric> };
};

export function DashboardView({ store }: { store: Store }) {
  const { readOnly, publicDemo } = useScope();
  const params = useSearchParams();
  const period = periodFromParams(params, store.timezone);
  const { data, stale, error, loading, reload } = useApi<Dashboard>(
    // Le jeu fictif n'a pas d'historique avant sa période : pas de comparaison trompeuse en démo publique.
    `/stores/${store.id}/dashboard?${periodQuery(period)}${publicDemo || store.is_demo ? "&compare=false" : ""}`,
  );
  const d = data ?? stale;

  return (
    <div className="mx-auto flex max-w-7xl flex-col gap-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold">Vue d&apos;ensemble</h1>
          <p className="mt-1 text-sm text-ink-muted">
            Commandes créées du {formatDay(period.start)} au {formatDay(period.end)} (inclus), avec leur statut actuel.
          </p>
        </div>
        <PeriodPicker timeZone={store.timezone} />
      </header>
      {error && <ErrorBlock message={error} onRetry={reload} />}
      {!d && !error && <LoadingBlock label="Chargement du tableau de bord" rows={4} />}
      {d && !readOnly && !store.is_demo && <StartChecklist d={d} />}
      {d && d.data_state.orders_total > 0 && (
        <div className={loading ? "opacity-60 transition-opacity" : undefined} aria-busy={loading}>
          <DashboardBody d={d} store={store} onChange={reload} />
        </div>
      )}
    </div>
  );
}

const CHECKLIST = [
  { type: "ORDERS", label: "Commandes", help: "Export de votre boutique (une ligne par article)." },
  { type: "PRODUCTS", label: "Coûts produits", help: "Coût d'achat unitaire par SKU." },
  { type: "AD_SPEND", label: "Dépenses publicitaires", help: "Dépenses journalières par canal et campagne." },
  { type: "DELIVERY", label: "Livraison", help: "Export transporteur : statuts, frais, montants collectés." },
  { type: "SETTLEMENTS", label: "Versements", help: "Virements reçus du transporteur (trésorerie)." },
] as const;

/** Liste de démarrage : disparaît quand chaque type de fichier a été importé au moins une fois. */
function StartChecklist({ d }: { d: Dashboard }) {
  const done = (t: string) => Boolean(d.data_state.last_import[t]);
  if (CHECKLIST.every((c) => done(c.type))) return null;
  const n = CHECKLIST.filter((c) => done(c.type)).length;
  return (
    <Card className="p-6">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-base font-semibold">Démarrage : {n}/{CHECKLIST.length} imports</h2>
        <ScopedLink href="/app/settings" className="text-sm font-medium text-accent hover:underline">Tarifs par défaut</ScopedLink>
      </div>
      <p className="mt-1 text-sm text-ink-muted">Dans cet ordre de préférence. Chaque import passe par un aperçu : rien n&apos;est enregistré avant votre validation.</p>
      <ol className="mt-4 flex flex-col divide-y divide-line">
        {CHECKLIST.map((c, i) => (
          <li key={c.type} className="flex flex-wrap items-center gap-x-4 gap-y-1 py-2 text-sm">
            <span aria-hidden className={done(c.type) ? "text-positive" : "text-ink-muted"}>{done(c.type) ? "✓" : `${i + 1}.`}</span>
            <span className="min-w-40 font-medium">{c.label}<span className="sr-only">{done(c.type) ? " : importé" : " : à faire"}</span></span>
            <span className="flex-1 text-ink-muted">{c.help}</span>
            <a href={`${config.apiUrl}/import-templates/${c.type}.csv`} className="text-accent hover:underline" download>Modèle CSV</a>
            {!done(c.type) && <ScopedLink href="/app/imports" className="font-medium text-accent hover:underline">Importer</ScopedLink>}
          </li>
        ))}
      </ol>
    </Card>
  );
}

function DashboardBody({ d, store, onChange }: { d: Dashboard; store: Store; onChange: () => void }) {
  const { readOnly } = useScope();
  const s = d.summary;
  const prev = d.previous?.summary;
  const alerts: React.ReactNode[] = [];
  const q = `start=${d.period.start}&end=${d.period.end}`;
  if (s.incomplete_orders > 0)
    alerts.push(
      <li key="inc">
        <ScopedLink className="font-medium text-accent hover:underline" href={`/app/orders?${q}&incomplete=1`}>
          {s.incomplete_orders} commande{s.incomplete_orders > 1 ? "s" : ""} incomplète{s.incomplete_orders > 1 ? "s" : ""}
        </ScopedLink>{" "}: certains coûts ou remboursements sont inconnus.
      </li>,
    );
  if (s.missing_product_cost_orders > 0)
    alerts.push(
      <li key="cost">
        <ScopedLink className="font-medium text-accent hover:underline" href={`/app/products?${q}`}>
          {s.missing_product_cost_orders} commande{s.missing_product_cost_orders > 1 ? "s" : ""} sans coût produit
        </ScopedLink>{" "}: renseignez les coûts et appliquez-les.
      </li>,
    );
  if (s.unknown_status_count > 0)
    alerts.push(<li key="unk">{s.unknown_status_count} commande(s) au statut inconnu : associez les libellés lors du prochain import.</li>);
  if (d.data_state.stale_shipments > 0)
    alerts.push(
      <li key="stale">
        <ScopedLink className="font-medium text-accent hover:underline" href={`/app/orders?status=SHIPPED`}>
          {d.data_state.stale_shipments} expédition(s) sans nouvelles depuis plus de {d.data_state.stale_shipment_days} jours
        </ScopedLink>.
      </li>,
    );
  if (d.invalid_orders > 0) alerts.push(<li key="inv">{d.invalid_orders} commande(s) incohérente(s) exclue(s) du calcul.</li>);
  if (s.warnings.includes("OPEN_ORDERS_IN_COHORT"))
    alerts.push(<li key="open">Des commandes de la période ne sont pas encore clôturées : les résultats évolueront.</li>);

  return (
    <div className="flex flex-col gap-6">
      {alerts.length > 0 && (
        <Alert variant="warning" title="Données à compléter">
          <ul className="mt-1 flex list-disc flex-col gap-1 pl-4">{alerts}</ul>
        </Alert>
      )}
      {d.ad_coverage.state === "UNCONFIRMED" && !readOnly && <CoveragePrompt d={d} store={store} onDone={onChange} />}

      <section aria-labelledby="kpi-result">
        <h2 id="kpi-result" className="sr-only">Résultat</h2>
        <dl className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
          <KpiTile label="CA net réalisé" metric={s.realized_revenue} previous={prev?.realized_revenue} hint={`CA potentiel (hors annulées) : ${formatMoney(d.summary.potential_revenue)}`} />
          <KpiTile label="Contribution avant publicité" metric={s.contribution_before_ads} previous={prev?.contribution_before_ads} signed />
          <KpiTile label="Dépenses publicitaires" metric={s.ad_spend} previous={prev?.ad_spend} />
          <KpiTile label="Contribution après publicité" metric={s.contribution_after_ads} previous={prev?.contribution_after_ads} signed />
        </dl>
      </section>

      <section aria-labelledby="kpi-rates">
        <h2 id="kpi-rates" className="mb-2 text-sm font-semibold">Indicateurs</h2>
        <dl className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
          <KpiTile label="Taux de contribution" metric={s.contribution_rate} kind="ratio" previous={prev?.contribution_rate} signed />
          <KpiTile label="Taux de livraison (clôturées)" metric={s.delivery_rate_closed} kind="ratio" previous={prev?.delivery_rate_closed} />
          <KpiTile label="Taux de refus (clôturées)" metric={s.refusal_rate_closed} kind="ratio" previous={prev?.refusal_rate_closed} />
          <KpiTile label="Panier moyen réalisé" metric={s.average_realized_basket} previous={prev?.average_realized_basket} />
          <KpiTile label="Pub par commande livrée" metric={s.ad_cost_per_delivered_order} />
          <KpiTile label="CA / pub" metric={s.revenue_to_ad_ratio} kind="multiple" previous={prev?.revenue_to_ad_ratio} />
        </dl>
      </section>

      <Card className="p-5">
        <h2 className="text-sm font-semibold">Contribution avant publicité par jour</h2>
        <div className="mt-3"><DailyChart points={d.series} /></div>
      </Card>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card className="p-5">
          <h2 className="text-sm font-semibold">Coûts directs</h2>
          <table className="mt-3 w-full text-sm">
            <tbody>
              {Object.entries(s.costs).map(([k, m]) => (
                <tr key={k} className="border-t border-line first:border-t-0">
                  <th scope="row" className="py-2 text-left font-normal text-ink-soft">{COST_LABEL[k] ?? k}</th>
                  <td className="py-2 text-right">
                    <MoneyText value={m.value} />
                    {m.value === null && m.known_subtotal !== null && <span className="block text-xs text-ink-muted">partiel {formatMoney(m.known_subtotal)}</span>}
                  </td>
                </tr>
              ))}
              <tr className="border-t border-line-strong font-semibold">
                <th scope="row" className="py-2 text-left">Total</th>
                <td className="py-2 text-right"><MoneyText value={s.direct_costs.value} /></td>
              </tr>
              <tr className="border-t border-line">
                <th scope="row" className="py-2 text-left font-normal text-ink-soft">dont coût des refus et retours</th>
                <td className="py-2 text-right"><MoneyText value={s.refused_returned_cost_total.value} /></td>
              </tr>
            </tbody>
          </table>
        </Card>
        <Card className="p-5">
          <h2 className="text-sm font-semibold">Statuts ({s.orders_created} commandes)</h2>
          <ul className="mt-3 grid grid-cols-2 gap-2 text-sm">
            {Object.entries(s.status_counts).filter(([, n]) => n > 0).map(([k, n]) => (
              <li key={k} className="flex justify-between rounded-md bg-canvas px-3 py-2">
                <ScopedLink href={`/app/orders?${q}&status=${k}`} className="inline-flex min-h-6 items-center text-ink-soft hover:text-accent hover:underline">{statusFr(k)}</ScopedLink>
                <span className="tabular font-medium">{n}</span>
              </li>
            ))}
          </ul>
          <h3 className="mt-5 text-sm font-semibold">Seuil de rentabilité indicatif</h3>
          {d.break_even.computable ? (
            <p className="mt-1 text-sm text-ink-soft">
              Budget publicitaire maximal à résultat nul : <MoneyText value={d.break_even.max_ad_budget} /> sur la période.
              <span className="block text-xs text-ink-muted">{d.break_even.message}</span>
            </p>
          ) : (
            <p className="mt-1 text-sm text-ink-muted">{d.break_even.message}</p>
          )}
        </Card>
      </div>

      {d.products_worst.length > 0 && (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <ProductRankCard title="Produits les moins contributeurs" items={d.products_worst} q={q} />
          <ProductRankCard title="Produits les plus contributeurs" items={d.products_best} q={q} />
        </div>
      )}
    </div>
  );
}

function statusFr(k: string) {
  return (STATUS_LABEL as Record<string, string>)[k] ?? k;
}

function ProductRankCard({ title, items, q }: { title: string; items: ProductRank[]; q: string }) {
  return (
    <Card className="p-5">
      <h2 className="text-sm font-semibold">{title}</h2>
      <p className="text-xs text-ink-muted">Contribution avant publicité (provisoire si incomplète)</p>
      <ul className="mt-3 flex flex-col">
        {items.map((p) => (
          <li key={p.sku} className="flex items-center justify-between border-t border-line py-2 text-sm first:border-t-0">
            <ScopedLink href={`/app/products?${q}`} className="truncate hover:text-accent hover:underline">{p.sku}</ScopedLink>
            <span className="text-right">
              <MoneyText value={p.contribution_before_ads.value ?? p.contribution_before_ads.known_subtotal} signed />
              {!p.contribution_before_ads.complete && <span className="block text-xs text-warning">partiel</span>}
            </span>
          </li>
        ))}
      </ul>
    </Card>
  );
}

function CoveragePrompt({ d, store, onDone }: { d: Dashboard; store: Store; onDone: () => void }) {
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  async function confirm(status: "CONFIRMED_COMPLETE" | "CONFIRMED_NONE") {
    setBusy(status);
    setError(null);
    try {
      await api(`/stores/${store.id}/ad-coverage`, { method: "POST", body: { start: d.period.start, end: d.period.end, status } });
      onDone();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Erreur inattendue.");
    } finally {
      setBusy(null);
    }
  }
  const hasSpend = (d.summary.ad_spend.known_subtotal ?? "0.00") !== "0.00";
  return (
    <Alert variant="info" title="Dépenses publicitaires à confirmer">
      Le résultat après publicité n&apos;est calculé que si vous confirmez que les dépenses du {formatDay(d.period.start)} au{" "}
      {formatDay(d.period.end)} sont toutes importées ({formatMoney(d.summary.ad_spend.known_subtotal ?? "0")} à ce jour).
      {error && <span className="mt-1 block text-negative">{error}</span>}
      <span className="mt-2 flex flex-wrap gap-2">
        <Button variant="secondary" className="h-8" loading={busy === "CONFIRMED_COMPLETE"} onClick={() => confirm("CONFIRMED_COMPLETE")}>
          Oui, elles sont complètes
        </Button>
        {!hasSpend && (
          <Button variant="secondary" className="h-8" loading={busy === "CONFIRMED_NONE"} onClick={() => confirm("CONFIRMED_NONE")}>
            Aucune dépense sur la période
          </Button>
        )}
        <ScopedLink href="/app/imports" className="inline-flex h-8 items-center text-sm font-medium text-accent hover:underline">Importer des dépenses</ScopedLink>
      </span>
    </Alert>
  );
}
