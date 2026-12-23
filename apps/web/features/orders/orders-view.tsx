"use client";

import { ScopedLink } from "@/lib/scope";
import clsx from "clsx";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { PeriodPicker } from "@/components/app/period-picker";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { MoneyText } from "@/components/ui/metric";
import { EmptyBlock, ErrorBlock, LoadingBlock } from "@/components/ui/states";
import { formatMoney } from "@/lib/format";
import { missingLabel, STATUS_LABEL, STATUS_TONE } from "@/lib/labels";
import { formatDay, periodFromParams, periodQuery } from "@/lib/period";
import type { Metric, OrderStatus, Store } from "@/lib/types";
import { useApi } from "@/lib/use-api";

export type OrderRow = {
  id: string;
  source: string;
  external_order_id: string;
  created_at: string;
  status: OrderStatus;
  raw_status: string | null;
  carrier: string | null;
  tracking_id: string | null;
  lines: number;
  units: number;
  potential_amount: string;
  realized_net_revenue: string | null;
  direct_cost: string | null;
  known_direct_cost: string;
  contribution_before_ads: string | null;
  complete: boolean;
  missing: string[];
  anomalies: string[];
};

type OrderList = {
  items: OrderRow[];
  total: number;
  page: number;
  page_size: number;
  invalid_orders: number;
  totals: { potential_amount: string; realized_net_revenue: Metric; contribution_before_ads: Metric; incomplete: number };
};

const STATUSES: OrderStatus[] = ["DELIVERED", "REFUSED", "RETURNED", "SHIPPED", "CONFIRMED", "NEW", "CANCELLED", "UNKNOWN"];
const SORTS = [
  ["created_desc", "Plus récentes"],
  ["created_asc", "Plus anciennes"],
  ["contribution_asc", "Contribution croissante"],
  ["contribution_desc", "Contribution décroissante"],
] as const;
const PAGE_SIZE = 50;

function dateTime(iso: string, tz: string) {
  return new Intl.DateTimeFormat("fr-MA", { dateStyle: "short", timeStyle: "short", timeZone: tz }).format(new Date(iso));
}

export function OrdersView({ store }: { store: Store }) {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const period = periodFromParams(params, store.timezone);
  const status = params.getAll("status");
  const sort = params.get("sort") ?? "created_desc";
  const incomplete = params.get("incomplete") === "1";
  const page = Math.max(1, Number(params.get("page") ?? "1") || 1);
  const search = params.get("q") ?? "";
  const [draftSearch, setDraftSearch] = useState(search);

  const apiQuery = new URLSearchParams(periodQuery(period));
  status.forEach((s) => apiQuery.append("status", s));
  if (search) apiQuery.set("q", search);
  if (incomplete) apiQuery.set("incomplete", "true");
  apiQuery.set("sort", sort);
  apiQuery.set("page", String(page));
  apiQuery.set("page_size", String(PAGE_SIZE));
  const { data, stale, error, loading, reload } = useApi<OrderList>(`/stores/${store.id}/orders?${apiQuery}`);
  const d = data ?? stale;

  function update(mut: (p: URLSearchParams) => void) {
    const next = new URLSearchParams(params);
    mut(next);
    if (!next.has("page-keep")) next.delete("page");
    next.delete("page-keep");
    router.replace(`${pathname}?${next.toString()}`, { scroll: false });
  }

  const pages = d ? Math.max(1, Math.ceil(d.total / PAGE_SIZE)) : 1;
  return (
    <div className="mx-auto flex max-w-7xl flex-col gap-5">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold">Commandes</h1>
          <p className="mt-1 text-sm text-ink-muted">Créées du {formatDay(period.start)} au {formatDay(period.end)}. Contribution avant publicité.</p>
        </div>
        <PeriodPicker timeZone={store.timezone} />
      </header>

      <div className="flex flex-wrap items-end gap-3 rounded-[--radius-card] border border-line bg-surface p-3">
        <form
          className="flex items-end gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            update((p) => (draftSearch.trim() ? p.set("q", draftSearch.trim()) : p.delete("q")));
          }}
        >
          <label className="flex flex-col gap-1 text-xs text-ink-muted">
            N° commande ou suivi
            <input type="search" value={draftSearch} onChange={(e) => setDraftSearch(e.target.value)} maxLength={120} className="h-9 w-48 rounded-lg border border-line-strong bg-surface px-2 text-sm text-ink" />
          </label>
          <Button type="submit" variant="secondary" className="h-9">Rechercher</Button>
        </form>
        <label className="flex flex-col gap-1 text-xs text-ink-muted">
          Statut
          <select
            className="h-9 rounded-lg border border-line-strong bg-surface px-2 text-sm text-ink"
            value={status.length === 1 ? status[0] : ""}
            onChange={(e) => update((p) => { p.delete("status"); if (e.target.value) p.set("status", e.target.value); })}
          >
            <option value="">Tous</option>
            {STATUSES.map((s) => <option key={s} value={s}>{STATUS_LABEL[s]}</option>)}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-xs text-ink-muted">
          Tri
          <select className="h-9 rounded-lg border border-line-strong bg-surface px-2 text-sm text-ink" value={sort} onChange={(e) => update((p) => p.set("sort", e.target.value))}>
            {SORTS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select>
        </label>
        <label className="flex h-9 items-center gap-2 text-sm">
          <input type="checkbox" checked={incomplete} onChange={(e) => update((p) => (e.target.checked ? p.set("incomplete", "1") : p.delete("incomplete")))} className="accent-[--color-accent]" />
          Incomplètes seulement
        </label>
      </div>

      {error && <ErrorBlock message={error} onRetry={reload} />}
      {!d && !error && <LoadingBlock label="Chargement des commandes" rows={6} />}
      {d && (
        <div className={clsx("flex flex-col gap-3", loading && "opacity-60")} aria-busy={loading}>
          <p className="text-sm text-ink-soft">
            <span className="font-medium text-ink">{d.total}</span> commande{d.total > 1 ? "s" : ""} · contribution{" "}
            {d.totals.contribution_before_ads.value !== null ? (
              <MoneyText value={d.totals.contribution_before_ads.value} signed />
            ) : (
              <>indisponible ({d.totals.incomplete} incomplète{d.totals.incomplete > 1 ? "s" : ""}, provisoire partiel {formatMoney(d.totals.contribution_before_ads.known_subtotal)})</>
            )}
          </p>
          {d.items.length === 0 ? (
            <EmptyBlock title="Aucune commande ne correspond.">Changez la période ou les filtres.</EmptyBlock>
          ) : (
            <div role="region" aria-label="Commandes (défilement horizontal)" tabIndex={0} className="overflow-x-auto rounded-[--radius-card] border border-line bg-surface">
              <table className="w-full min-w-[860px] text-sm">
                <caption className="sr-only">Liste des commandes</caption>
                <thead className="bg-canvas text-left text-xs text-ink-muted">
                  <tr>
                    <th scope="col" className="px-3 py-2 font-medium">Commande</th>
                    <th scope="col" className="px-3 py-2 font-medium">Créée le</th>
                    <th scope="col" className="px-3 py-2 font-medium">Statut</th>
                    <th scope="col" className="px-3 py-2 font-medium">Transporteur</th>
                    <th scope="col" className="px-3 py-2 text-right font-medium">Montant dû</th>
                    <th scope="col" className="px-3 py-2 text-right font-medium">CA réalisé</th>
                    <th scope="col" className="px-3 py-2 text-right font-medium">Coûts directs</th>
                    <th scope="col" className="px-3 py-2 text-right font-medium">Contribution</th>
                  </tr>
                </thead>
                <tbody>
                  {d.items.map((o) => (
                    <tr key={o.id} className="border-t border-line align-top hover:bg-canvas/60">
                      <td className="px-3 py-2">
                        <ScopedLink href={`/app/orders/${o.id}`} className="font-medium text-accent hover:underline">{o.external_order_id}</ScopedLink>
                        <span className="block text-xs text-ink-muted">{o.source} · {o.units} article{o.units > 1 ? "s" : ""}</span>
                      </td>
                      <td className="whitespace-nowrap px-3 py-2">{dateTime(o.created_at, store.timezone)}</td>
                      <td className="px-3 py-2"><Badge tone={STATUS_TONE[o.status]}>{STATUS_LABEL[o.status]}</Badge></td>
                      <td className="px-3 py-2 text-ink-soft">{o.carrier ?? "—"}</td>
                      <td className="px-3 py-2 text-right"><MoneyText value={o.potential_amount} /></td>
                      <td className="px-3 py-2 text-right"><MoneyText value={o.realized_net_revenue} /></td>
                      <td className="px-3 py-2 text-right"><MoneyText value={o.direct_cost} /></td>
                      <td className="px-3 py-2 text-right">
                        <MoneyText value={o.contribution_before_ads} signed />
                        {!o.complete && (
                          <span className="block text-xs text-warning" title={o.missing.map(missingLabel).join(", ")}>
                            Manque : {o.missing.slice(0, 2).map(missingLabel).join(", ")}{o.missing.length > 2 ? "…" : ""}
                          </span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {pages > 1 && (
            <nav aria-label="Pagination" className="flex items-center justify-end gap-2 text-sm">
              <Button variant="secondary" className="h-8" disabled={page <= 1} onClick={() => update((p) => { p.set("page", String(page - 1)); p.set("page-keep", "1"); })}>Précédente</Button>
              <span className="tabular text-ink-soft">Page {page} / {pages}</span>
              <Button variant="secondary" className="h-8" disabled={page >= pages} onClick={() => update((p) => { p.set("page", String(page + 1)); p.set("page-keep", "1"); })}>Suivante</Button>
            </nav>
          )}
        </div>
      )}
    </div>
  );
}
