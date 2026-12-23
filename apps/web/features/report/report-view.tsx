"use client";

import clsx from "clsx";
import { Download, Printer } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { PeriodPicker } from "@/components/app/period-picker";
import { Button } from "@/components/ui/button";
import { ErrorBlock, LoadingBlock } from "@/components/ui/states";
import { download } from "@/lib/api";
import { formatMoney, formatPercentFromRatio } from "@/lib/format";
import { COST_LABEL, REASON_LABEL } from "@/lib/labels";
import { formatDay, periodFromParams, periodQuery } from "@/lib/period";
import type { Metric, Store } from "@/lib/types";
import { useApi } from "@/lib/use-api";

type Dash = { summary: Record<string, Metric | number | string | Record<string, Metric> | string[]>; ad_coverage: { state: string }; break_even: { computable: boolean; max_ad_budget: string | null; message: string } };
type Products = { items: { sku: string; name: string | null; summary: { orders: number; realized_revenue: Metric; contribution_before_ads: Metric; assigned_ad_spend: string; contribution_after_assigned_ads: Metric } | null }[]; unallocated_ad_spend: string; reconciled_store_contribution: Metric };
type Carriers = { carriers: { carrier: string; orders: number; delivery_rate_closed: Metric; refusal_rate_closed: Metric; carrier_fees: Metric }[] };
type Cash = { orders: { expected: { value: string | null; known_subtotal: string }; received: string; balance: { value: string | null; known_subtotal: string } }; settlements_total: string; unallocated_all_time: string };

function mv(m: Metric | undefined, kind: "money" | "ratio" = "money") {
  if (!m) return "—";
  if (m.value === null) return `— (${REASON_LABEL[m.reason ?? ""] ?? "incomplet"}${m.known_subtotal !== null && kind === "money" ? ` ; partiel ${formatMoney(m.known_subtotal)}` : ""})`;
  const v = kind === "money" ? formatMoney(m.value) : formatPercentFromRatio(m.value);
  return m.complete ? v : `${v} (partiel)`;
}

export function ReportView({ store }: { store: Store }) {
  const params = useSearchParams();
  const period = periodFromParams(params, store.timezone);
  const pq = periodQuery(period);
  const dash = useApi<Dash>(`/stores/${store.id}/dashboard?${pq}&compare=false`);
  const prods = useApi<Products>(`/stores/${store.id}/products?${pq}`);
  const carriers = useApi<Carriers>(`/stores/${store.id}/delivery/carriers?${pq}`);
  const cash = useApi<Cash>(`/stores/${store.id}/cash?${pq}`);
  const err = dash.error ?? prods.error ?? carriers.error ?? cash.error;
  const ready = dash.data && prods.data && carriers.data && cash.data;
  const s = dash.data?.summary as Record<string, Metric> & { orders_created: number; incomplete_orders: number; costs: Record<string, Metric> } | undefined;

  return (
    <div className="mx-auto flex max-w-4xl flex-col gap-6 print:max-w-none">
      <div className="flex flex-wrap items-end justify-between gap-3 print:hidden">
        <h1 className="text-xl font-semibold">Rapport</h1>
        <div className="flex flex-wrap items-end gap-2">
          <PeriodPicker timeZone={store.timezone} />
          <Button variant="secondary" className="h-9" onClick={() => download(`/stores/${store.id}/exports/orders.csv?${pq}`, `commandes-${period.start}_${period.end}.csv`)}><Download className="size-4" aria-hidden /> Commandes CSV</Button>
          <Button variant="secondary" className="h-9" onClick={() => download(`/stores/${store.id}/exports/products.csv?${pq}`, `produits-${period.start}_${period.end}.csv`)}><Download className="size-4" aria-hidden /> Produits CSV</Button>
          <Button className="h-9" onClick={() => window.print()} disabled={!ready}><Printer className="size-4" aria-hidden /> Imprimer / PDF</Button>
        </div>
      </div>
      {err && <ErrorBlock message={err} />}
      {!ready && !err && <LoadingBlock rows={5} />}
      {ready && s && (
        <article className="flex flex-col gap-6 rounded-[--radius-card] border border-line bg-surface p-4 text-sm sm:p-8 print:border-0 print:p-0">
          <header className="border-b border-line pb-4">
            <p className="text-xs uppercase tracking-wide text-ink-muted">Rapport de rentabilité</p>
            <h2 className="text-2xl font-semibold">{store.name}</h2>
            <p className="text-ink-soft">Commandes créées du {formatDay(period.start)} au {formatDay(period.end)} (inclus, {store.timezone}) · MAD · édité le {formatDay(new Date().toISOString().slice(0, 10))}</p>
            {s.incomplete_orders > 0 && <p className="mt-2 text-warning">{s.incomplete_orders} commande(s) incomplète(s) : certains totaux sont partiels ou indisponibles.</p>}
            {dash.data!.ad_coverage.state === "UNCONFIRMED" && <p className="mt-1 text-warning">Dépenses publicitaires non confirmées : résultat après publicité indisponible.</p>}
          </header>
          <Section title="Résultat opérationnel">
            <KV k="Commandes créées" v={String(s.orders_created)} />
            <KV k="CA net réalisé" v={mv(s.realized_revenue)} />
            {Object.entries(s.costs).map(([k, m]) => <KV key={k} k={`− ${COST_LABEL[k]}`} v={mv(m)} />)}
            <KV k="Contribution avant publicité" v={mv(s.contribution_before_ads)} strong />
            <KV k="− Publicité" v={mv(s.ad_spend)} />
            <KV k="Contribution après publicité" v={mv(s.contribution_after_ads)} strong />
            <KV k="Taux de contribution" v={mv(s.contribution_rate, "ratio")} />
            <KV k="Taux de livraison (clôturées)" v={mv(s.delivery_rate_closed, "ratio")} />
            <KV k="Taux de refus (clôturées)" v={mv(s.refusal_rate_closed, "ratio")} />
            <KV k="Seuil indicatif" v={dash.data!.break_even.computable ? `budget pub max. ${formatMoney(dash.data!.break_even.max_ad_budget)}` : dash.data!.break_even.message} />
          </Section>
          <Section title="Produits">
            <div role="region" aria-label="Produits du rapport (défilement horizontal)" tabIndex={0} className="overflow-x-auto"><table className="w-full min-w-[480px] print:min-w-0">
              <thead className="text-left text-xs text-ink-muted"><tr><th className="py-1">SKU</th><th className="py-1 text-right">Cmd</th><th className="py-1 text-right">CA réalisé</th><th className="py-1 text-right">Avant pub</th><th className="py-1 text-right">Pub affectée</th><th className="py-1 text-right">Après pub affectée</th></tr></thead>
              <tbody>
                {prods.data!.items.filter((p) => p.summary).map((p) => (
                  <tr key={p.sku} className="border-t border-line">
                    <td className="py-1">{p.sku}</td>
                    <td className="tabular py-1 text-right">{p.summary!.orders}</td>
                    <td className="tabular py-1 text-right">{formatMoney(p.summary!.realized_revenue.value)}</td>
                    <td className="tabular py-1 text-right">{formatMoney(p.summary!.contribution_before_ads.value)}</td>
                    <td className="tabular py-1 text-right">{formatMoney(p.summary!.assigned_ad_spend)}</td>
                    <td className="tabular py-1 text-right">{formatMoney(p.summary!.contribution_after_assigned_ads.value)}</td>
                  </tr>
                ))}
              </tbody>
            </table></div>
            <p className="mt-2 text-xs text-ink-muted">Publicité non allouée : {formatMoney(prods.data!.unallocated_ad_spend)} · rapprochement boutique : {mv(prods.data!.reconciled_store_contribution)}</p>
          </Section>
          <Section title="Transporteurs">
            <div role="region" aria-label="Transporteurs du rapport (défilement horizontal)" tabIndex={0} className="overflow-x-auto"><table className="w-full min-w-[480px] print:min-w-0">
              <thead className="text-left text-xs text-ink-muted"><tr><th className="py-1">Transporteur</th><th className="py-1 text-right">Cmd</th><th className="py-1 text-right">Livraison</th><th className="py-1 text-right">Refus</th><th className="py-1 text-right">Frais transport</th></tr></thead>
              <tbody>
                {carriers.data!.carriers.map((c) => (
                  <tr key={c.carrier} className="border-t border-line">
                    <td className="py-1">{c.carrier}</td>
                    <td className="tabular py-1 text-right">{c.orders}</td>
                    <td className="tabular py-1 text-right">{formatPercentFromRatio(c.delivery_rate_closed.value)}</td>
                    <td className="tabular py-1 text-right">{formatPercentFromRatio(c.refusal_rate_closed.value)}</td>
                    <td className="tabular py-1 text-right">{formatMoney(c.carrier_fees.value)}</td>
                  </tr>
                ))}
              </tbody>
            </table></div>
          </Section>
          <Section title="Trésorerie COD (hors résultat)">
            <KV k="Attendu des commandes de la période" v={cash.data!.orders.expected.value !== null ? formatMoney(cash.data!.orders.expected.value) : `— (connu ${formatMoney(cash.data!.orders.expected.known_subtotal)})`} />
            <KV k="Reçu et alloué" v={formatMoney(cash.data!.orders.received)} />
            <KV k="Reste à recevoir" v={cash.data!.orders.balance.value !== null ? formatMoney(cash.data!.orders.balance.value) : `— (connu ${formatMoney(cash.data!.orders.balance.known_subtotal)})`} />
            <KV k="Versements reçus sur la période" v={formatMoney(cash.data!.settlements_total)} />
            <KV k="Versements non alloués (tous)" v={formatMoney(cash.data!.unallocated_all_time)} />
          </Section>
          <footer className="border-t border-line pt-3 text-xs text-ink-muted">
            Montants en dirhams, arrondis au centime. « — » = donnée inconnue, jamais comptée comme zéro. Les encaissements n&apos;entrent pas dans le résultat.
          </footer>
        </article>
      )}
    </div>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="break-inside-avoid">
      <h3 className="mb-2 text-base font-semibold">{title}</h3>
      {children}
    </section>
  );
}

function KV({ k, v, strong }: { k: string; v: string; strong?: boolean }) {
  return (
    <div className={`flex justify-between gap-4 border-t border-line py-1 first:border-t-0 ${strong ? "font-semibold" : ""}`}>
      <span className={clsx("shrink-0", strong ? "" : "text-ink-soft")}>{k}</span>
      <span className="tabular min-w-0 text-right break-words">{v}</span>
    </div>
  );
}
