"use client";

import { ScopedLink } from "@/lib/scope";
import clsx from "clsx";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { PeriodPicker } from "@/components/app/period-picker";
import { Badge } from "@/components/ui/badge";
import { MoneyText } from "@/components/ui/metric";
import { EmptyBlock, ErrorBlock, LoadingBlock } from "@/components/ui/states";
import { formatMoney, formatPercentFromRatio } from "@/lib/format";
import { missingLabel, STATUS_LABEL, STATUS_TONE } from "@/lib/labels";
import { formatDay, periodFromParams, periodQuery } from "@/lib/period";
import type { Metric, OrderStatus, Store } from "@/lib/types";
import { useApi } from "@/lib/use-api";

type CarrierRow = {
  carrier: string; orders: number; in_transit: number; stale_shipments: number;
  delivery_rate_closed: Metric; refusal_rate_closed: Metric; kept_delivery_rate: Metric;
  outbound_fees: Metric; return_fees: Metric; carrier_fees: Metric; avg_outbound_fee_known: string | null; outbound_fee_unknown_orders: number;
  refused_returned_cost: Metric; status_counts: Record<string, number>;
};
type QueueItem = { id: string; external_order_id: string; source: string; created_at: string; status: OrderStatus; carrier: string | null; tracking_id: string | null; last_event_at: string | null; reasons: string[]; missing: string[] };
type Queue = { counts: Record<string, number>; items: QueueItem[]; total: number; truncated: boolean; stale_shipment_days: number };

const REASON: Record<string, { label: string; help: string }> = {
  STALE_SHIPMENT: { label: "Expédition sans nouvelles", help: "Relancez le transporteur, puis importez son export." },
  UNKNOWN_STATUS: { label: "Statut inconnu", help: "Associez le libellé lors du prochain import." },
  LOST_QUANTITY_UNKNOWN: { label: "Récupération inconnue", help: "Indiquez si la marchandise est revenue (fiche commande)." },
  MISSING_FEES: { label: "Frais inconnus", help: "Importez l'export transporteur ou renseignez un tarif par défaut." },
  REFUND_UNKNOWN: { label: "Remboursement inconnu", help: "Renseignez le remboursement (0 si aucun)." },
  MISSING_PRODUCT_COST: { label: "Coût produit manquant", help: "Renseignez le coût du produit et appliquez-le." },
};

export function DeliveryView({ store }: { store: Store }) {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const period = periodFromParams(params, store.timezone);
  const reason = params.get("reason");
  const pq = periodQuery(period);
  const carriers = useApi<{ carriers: CarrierRow[]; stale_shipment_days: number }>(`/stores/${store.id}/delivery/carriers?${pq}`);
  const queue = useApi<Queue>(`/stores/${store.id}/delivery/queue?${pq}${reason ? `&reason=${reason}` : ""}`);
  const c = carriers.data ?? carriers.stale;
  const qd = queue.data ?? queue.stale;

  function setReason(r: string | null) {
    const next = new URLSearchParams(params);
    if (r) next.set("reason", r);
    else next.delete("reason");
    router.replace(`${pathname}?${next}`, { scroll: false });
  }

  return (
    <div className="mx-auto flex max-w-7xl flex-col gap-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold">Livraison</h1>
          <p className="mt-1 text-sm text-ink-muted">Commandes créées du {formatDay(period.start)} au {formatDay(period.end)}. Taux calculés sur les commandes clôturées.</p>
        </div>
        <PeriodPicker timeZone={store.timezone} />
      </header>

      <section aria-labelledby="carriers-title" className="flex flex-col gap-3">
        <h2 id="carriers-title" className="text-base font-semibold">Transporteurs</h2>
        {carriers.error && <ErrorBlock message={carriers.error} onRetry={carriers.reload} />}
        {!c && !carriers.error && <LoadingBlock rows={2} />}
        {c && c.carriers.length === 0 && <EmptyBlock title="Aucune commande sur la période." />}
        {c && c.carriers.length > 0 && (
          <div role="region" aria-label="Transporteurs (défilement horizontal)" tabIndex={0} className={clsx("overflow-x-auto rounded-[--radius-card] border border-line bg-surface", carriers.loading && "opacity-60")}>
            <table className="w-full min-w-[880px] text-sm">
              <thead className="bg-canvas text-left text-xs text-ink-muted">
                <tr>
                  <th scope="col" className="px-3 py-2 font-medium">Transporteur</th>
                  <th scope="col" className="px-3 py-2 text-right font-medium">Commandes</th>
                  <th scope="col" className="px-3 py-2 text-right font-medium">En transit</th>
                  <th scope="col" className="px-3 py-2 text-right font-medium">Livraison</th>
                  <th scope="col" className="px-3 py-2 text-right font-medium">Refus</th>
                  <th scope="col" className="px-3 py-2 text-right font-medium">Frais aller moyen</th>
                  <th scope="col" className="px-3 py-2 text-right font-medium">Frais aller + retour</th>
                  <th scope="col" className="px-3 py-2 text-right font-medium">Coût des refus/retours</th>
                </tr>
              </thead>
              <tbody>
                {c.carriers.map((r) => (
                  <tr key={r.carrier} className="border-t border-line align-top">
                    <th scope="row" className="px-3 py-2 text-left font-medium">{r.carrier}</th>
                    <td className="tabular px-3 py-2 text-right">{r.orders}</td>
                    <td className="tabular px-3 py-2 text-right">
                      {r.in_transit}
                      {r.stale_shipments > 0 && <span className="block text-xs text-warning">{r.stale_shipments} sans nouvelles</span>}
                    </td>
                    <td className="tabular px-3 py-2 text-right">{formatPercentFromRatio(r.delivery_rate_closed.value)}</td>
                    <td className="tabular px-3 py-2 text-right">{formatPercentFromRatio(r.refusal_rate_closed.value)}</td>
                    <td className="px-3 py-2 text-right">
                      <MoneyText value={r.avg_outbound_fee_known} />
                      {r.outbound_fee_unknown_orders > 0 && <span className="block text-xs text-warning">{r.outbound_fee_unknown_orders} inconnu(s)</span>}
                    </td>
                    <td className="px-3 py-2 text-right">
                      <MoneyText value={r.carrier_fees.value} />
                      {r.carrier_fees.value === null && <span className="block text-xs text-ink-muted">incomplet (partiel {formatMoney(r.carrier_fees.known_subtotal)})</span>}
                    </td>
                    <td className="px-3 py-2 text-right"><MoneyText value={r.refused_returned_cost.value} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section aria-labelledby="queue-title" className="flex flex-col gap-3">
        <div>
          <h2 id="queue-title" className="text-base font-semibold">À traiter</h2>
          <p className="text-xs text-ink-muted">Commandes qui empêchent un résultat complet ou attendent une action.</p>
        </div>
        {queue.error && <ErrorBlock message={queue.error} onRetry={queue.reload} />}
        {!qd && !queue.error && <LoadingBlock rows={3} />}
        {qd && (
          <>
            <div className="flex flex-wrap gap-2" role="group" aria-label="Filtrer par motif">
              <FilterChip active={!reason} onClick={() => setReason(null)} label="Tous" />
              {Object.entries(qd.counts).map(([k, n]) => (
                <FilterChip key={k} active={reason === k} onClick={() => setReason(k)} label={`${REASON[k]?.label ?? k} (${n})`} disabled={n === 0} />
              ))}
            </div>
            {reason && REASON[reason] && <p className="text-sm text-ink-soft">{REASON[reason].help}</p>}
            {qd.items.length === 0 ? (
              <EmptyBlock title="Rien à traiter sur la période." />
            ) : (
              <div role="region" aria-label="Commandes à traiter (défilement horizontal)" tabIndex={0} className={clsx("overflow-x-auto rounded-[--radius-card] border border-line bg-surface", queue.loading && "opacity-60")}>
                <table className="w-full min-w-[760px] text-sm">
                  <thead className="bg-canvas text-left text-xs text-ink-muted">
                    <tr>
                      {["Commande", "Statut", "Transporteur / suivi", "Dernier événement", "Motifs"].map((h) => <th key={h} scope="col" className="px-3 py-2 font-medium">{h}</th>)}
                    </tr>
                  </thead>
                  <tbody>
                    {qd.items.map((o) => (
                      <tr key={o.id} className="border-t border-line align-top">
                        <td className="px-3 py-2">
                          <ScopedLink href={`/app/orders/${o.id}`} className="font-medium text-accent hover:underline">{o.external_order_id}</ScopedLink>
                          <span className="block text-xs text-ink-muted">créée le {formatDay(o.created_at.slice(0, 10))}</span>
                        </td>
                        <td className="px-3 py-2"><Badge tone={STATUS_TONE[o.status]}>{STATUS_LABEL[o.status]}</Badge></td>
                        <td className="px-3 py-2 text-ink-soft">{o.carrier ?? "—"}{o.tracking_id && <span className="block text-xs">{o.tracking_id}</span>}</td>
                        <td className="px-3 py-2 text-ink-soft">{o.last_event_at ? formatDay(o.last_event_at.slice(0, 10)) : "—"}</td>
                        <td className="px-3 py-2">
                          <span className="flex flex-wrap gap-1">{o.reasons.map((r) => <Badge key={r} tone="warning">{REASON[r]?.label ?? r}</Badge>)}</span>
                          {o.missing.length > 0 && <span className="mt-1 block text-xs text-ink-muted">{o.missing.map(missingLabel).join(", ")}</span>}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                {qd.truncated && <p className="p-3 text-xs text-ink-muted">200 premières commandes sur {qd.total}.</p>}
              </div>
            )}
          </>
        )}
      </section>
    </div>
  );
}

function FilterChip({ active, label, onClick, disabled }: { active: boolean; label: string; onClick: () => void; disabled?: boolean }) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled && !active}
      aria-pressed={active}
      className={clsx(
        "rounded-full border px-3 py-1 text-xs font-medium",
        active ? "border-accent bg-accent-soft text-accent" : "border-line-strong text-ink-soft hover:bg-canvas",
        "disabled:cursor-not-allowed disabled:opacity-50",
      )}
    >
      {label}
    </button>
  );
}
