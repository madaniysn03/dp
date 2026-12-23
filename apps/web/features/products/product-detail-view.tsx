"use client";

import { ScopedLink, useScope } from "@/lib/scope";
import { ArrowLeft } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useState } from "react";
import { PeriodPicker } from "@/components/app/period-picker";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { KpiTile, MoneyText } from "@/components/ui/metric";
import { ErrorBlock, LoadingBlock } from "@/components/ui/states";
import { api, ApiError } from "@/lib/api";
import { formatMoney } from "@/lib/format";
import { STATUS_LABEL, STATUS_TONE } from "@/lib/labels";
import { moneyToInput, parseMoneyInput } from "@/lib/money-input";
import { formatDay, periodFromParams, periodQuery } from "@/lib/period";
import type { OrderStatus, Store } from "@/lib/types";
import { useApi } from "@/lib/use-api";
import { ALERT_LABEL, type ProductSummary } from "./products-view";

type ProductDetail = {
  id: string; sku: string; name: string | null; variant: string | null; current_unit_cost: string | null; active: boolean;
  summary: ProductSummary | null; cost_snapshots: { unit_cost: string; lines: number }[];
  orders: { id: string; external_order_id: string; created_at: string; status: OrderStatus; quantity: number; contribution_before_ads: string | null; complete: boolean }[];
};
type Preview = {
  unit_cost: string; scope: string; lines: number; orders: number; lines_with_previous_cost: number;
  contribution_before: { known: string; unknown_orders: number }; contribution_after: { known: string; unknown_orders: number };
  orders_becoming_complete: number; delta_on_known: string | null; fingerprint: string;
};

export function ProductDetailView({ store, productId }: { store: Store; productId: string }) {
  const { readOnly } = useScope();
  const params = useSearchParams();
  const period = periodFromParams(params, store.timezone);
  const { data, stale, error, reload } = useApi<ProductDetail>(`/stores/${store.id}/products/${productId}?${periodQuery(period)}`);
  const p = data ?? stale;
  if (error) return <ErrorBlock message={error} onRetry={reload} />;
  if (!p) return <LoadingBlock label="Chargement du produit" rows={4} />;
  const s = p.summary;
  return (
    <div className="mx-auto flex max-w-6xl flex-col gap-5">
      <ScopedLink href={`/app/products?${periodQuery(period)}`} className="inline-flex items-center gap-1 text-sm text-accent hover:underline"><ArrowLeft className="size-4" aria-hidden /> Produits</ScopedLink>
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold">{p.sku}</h1>
          <p className="mt-1 text-sm text-ink-muted">{[p.name, p.variant].filter(Boolean).join(" · ") || "Sans nom"} · commandes du {formatDay(period.start)} au {formatDay(period.end)}</p>
          {s && s.alerts.length > 0 && <p className="mt-2 flex flex-wrap gap-1">{s.alerts.map((a) => <Badge key={a} tone={a === "NEGATIVE_CONTRIBUTION" ? "negative" : "warning"}>{ALERT_LABEL[a] ?? a}</Badge>)}</p>}
        </div>
        <PeriodPicker timeZone={store.timezone} />
      </header>

      {s ? (
        <dl className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
          <KpiTile label="CA net réalisé" metric={s.realized_revenue} hint={`${s.orders} commande(s) · ${s.units_delivered} unité(s) livrée(s)`} />
          <KpiTile label="Coûts directs" metric={s.direct_costs} hint={s.units_lost_unknown ? "Unités perdues inconnues sur des refus/retours" : `${s.units_lost} unité(s) perdue(s)`} />
          <KpiTile label="Contribution avant publicité" metric={s.contribution_before_ads} signed />
          <KpiTile label="Après publicité affectée" metric={s.contribution_after_assigned_ads} signed hint={`Publicité affectée : ${formatMoney(s.assigned_ad_spend)}`} />
        </dl>
      ) : (
        <Alert variant="info">Aucune commande de ce produit sur la période.</Alert>
      )}

      {!readOnly && (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
          <CostCard store={store} product={p} onChanged={reload} />
          <ApplyCostCard store={store} product={p} onApplied={reload} />
        </div>
      )}

      <Card className="p-0">
        <h2 className="px-5 pt-4 text-sm font-semibold">Dernières commandes (50 max.)</h2>
        <div role="region" aria-label="Dernières commandes du produit (défilement horizontal)" tabIndex={0} className="mt-2 overflow-x-auto">
          <table className="w-full min-w-[560px] text-sm">
            <thead className="bg-canvas text-left text-xs text-ink-muted">
              <tr>
                <th scope="col" className="px-4 py-2 font-medium">Commande</th>
                <th scope="col" className="px-4 py-2 font-medium">Statut</th>
                <th scope="col" className="px-4 py-2 text-right font-medium">Qté</th>
                <th scope="col" className="px-4 py-2 text-right font-medium">Contribution commande</th>
              </tr>
            </thead>
            <tbody>
              {p.orders.map((o) => (
                <tr key={o.id} className="border-t border-line">
                  <td className="px-4 py-2"><ScopedLink href={`/app/orders/${o.id}`} className="font-medium text-accent hover:underline">{o.external_order_id}</ScopedLink></td>
                  <td className="px-4 py-2"><Badge tone={STATUS_TONE[o.status]}>{STATUS_LABEL[o.status]}</Badge></td>
                  <td className="tabular px-4 py-2 text-right">{o.quantity}</td>
                  <td className="px-4 py-2 text-right"><MoneyText value={o.contribution_before_ads} signed /></td>
                </tr>
              ))}
              {p.orders.length === 0 && <tr><td colSpan={4} className="px-4 py-6 text-center text-ink-muted">Aucune commande sur la période.</td></tr>}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}

function CostCard({ store, product, onChanged }: { store: Store; product: ProductDetail; onChanged: () => void }) {
  const [value, setValue] = useState(moneyToInput(product.current_unit_cost));
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(false);
  async function save(e: React.FormEvent) {
    e.preventDefault();
    const r = parseMoneyInput(value);
    if (!r.ok) return setError(r.error);
    setBusy(true);
    setError(null);
    try {
      await api(`/stores/${store.id}/products/${product.id}`, { method: "PATCH", body: { current_unit_cost: r.value } });
      setSaved(true);
      onChanged();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Erreur inattendue.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <Card className="p-5">
      <h2 className="text-sm font-semibold">Coût unitaire actuel</h2>
      <p className="mt-1 text-xs text-ink-muted">Utilisé pour les <strong>nouvelles</strong> commandes. Les commandes existantes gardent leur coût figé.</p>
      <form onSubmit={save} noValidate className="mt-3 flex flex-wrap items-start gap-2">
        <div className="flex flex-col gap-1">
          <label htmlFor="unit-cost" className="sr-only">Coût unitaire (DH)</label>
          <input id="unit-cost" inputMode="decimal" value={value} onChange={(e) => { setValue(e.target.value); setSaved(false); }} placeholder="inconnu"
            aria-invalid={error ? true : undefined} aria-describedby="unit-cost-msg" className={`h-10 w-36 rounded-lg border bg-surface px-3 text-sm ${error ? "border-negative" : "border-line-strong"}`} />
          <p id="unit-cost-msg" className={`text-xs ${error ? "text-negative" : "text-ink-muted"}`}>{error ?? (saved ? "Enregistré." : "En DH, ex. 85,50")}</p>
        </div>
        <Button type="submit" variant="secondary" loading={busy}>Enregistrer</Button>
      </form>
      <h3 className="mt-4 text-xs font-semibold text-ink-soft">Coûts figés sur les lignes de commande (toutes périodes)</h3>
      <ul className="mt-1 flex flex-wrap gap-2 text-xs">
        {product.cost_snapshots.map((c) => (
          <li key={c.unit_cost}><Badge tone={c.unit_cost === "inconnu" ? "warning" : "neutral"}>{c.unit_cost === "inconnu" ? "inconnu" : formatMoney(c.unit_cost)} × {c.lines}</Badge></li>
        ))}
        {product.cost_snapshots.length === 0 && <li className="text-ink-muted">Aucune ligne.</li>}
      </ul>
    </Card>
  );
}

function ApplyCostCard({ store, product, onApplied }: { store: Store; product: ProductDetail; onApplied: () => void }) {
  const [value, setValue] = useState(moneyToInput(product.current_unit_cost));
  const [scope, setScope] = useState<"MISSING_ONLY" | "ALL">("MISSING_ONLY");
  const [preview, setPreview] = useState<Preview | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function runPreview(e: React.FormEvent) {
    e.preventDefault();
    const r = parseMoneyInput(value);
    if (!r.ok || r.value === null) return setError(r.ok ? "Indiquez un coût." : r.error);
    setBusy(true);
    setError(null);
    setDone(null);
    try {
      setPreview(await api<Preview>(`/stores/${store.id}/products/${product.id}/apply-cost/preview`, { method: "POST", body: { unit_cost: r.value, scope } }));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Erreur inattendue.");
    } finally {
      setBusy(false);
    }
  }
  async function confirm() {
    if (!preview) return;
    setBusy(true);
    setError(null);
    try {
      const res = await api<{ applied_lines: number; orders: number }>(`/stores/${store.id}/products/${product.id}/apply-cost/confirm`, {
        method: "POST",
        body: { unit_cost: preview.unit_cost, scope: preview.scope, fingerprint: preview.fingerprint },
      });
      setDone(`${res.applied_lines} ligne(s) mise(s) à jour sur ${res.orders} commande(s).`);
      setPreview(null);
      onApplied();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Erreur inattendue.");
      setPreview(null);
    } finally {
      setBusy(false);
    }
  }
  return (
    <Card className="p-5">
      <h2 className="text-sm font-semibold">Appliquer un coût aux commandes existantes</h2>
      <p className="mt-1 text-xs text-ink-muted">Action explicite, avec aperçu de l&apos;impact avant confirmation. Les coûts corrigés à la main ne sont pas touchés.</p>
      {done && <div className="mt-3"><Alert variant="success">{done}</Alert></div>}
      {error && <div className="mt-3"><Alert variant="error">{error}</Alert></div>}
      <form onSubmit={runPreview} noValidate className="mt-3 flex flex-col gap-3">
        <div className="flex flex-wrap items-end gap-3">
          <label className="flex flex-col gap-1 text-sm font-medium">
            Coût unitaire (DH)
            <input inputMode="decimal" value={value} onChange={(e) => { setValue(e.target.value); setPreview(null); }} className="h-10 w-36 rounded-lg border border-line-strong bg-surface px-3 text-sm font-normal" />
          </label>
          <fieldset className="flex flex-col gap-1 text-sm">
            <legend className="font-medium">Lignes concernées</legend>
            <label className="flex items-center gap-2"><input type="radio" name="scope" checked={scope === "MISSING_ONLY"} onChange={() => { setScope("MISSING_ONLY"); setPreview(null); }} className="accent-[--color-accent]" /> Seulement celles sans coût</label>
            <label className="flex items-center gap-2"><input type="radio" name="scope" checked={scope === "ALL"} onChange={() => { setScope("ALL"); setPreview(null); }} className="accent-[--color-accent]" /> Toutes (remplace les coûts figés)</label>
          </fieldset>
        </div>
        <div><Button type="submit" variant="secondary" loading={busy && !preview}>Voir l&apos;impact</Button></div>
      </form>
      {preview && (
        <div className="mt-4 rounded-lg border border-line bg-canvas p-4 text-sm">
          {preview.lines === 0 ? (
            <p>Aucune ligne à modifier.</p>
          ) : (
            <>
              <p><strong>{preview.lines}</strong> ligne(s) sur <strong>{preview.orders}</strong> commande(s) passeront à {formatMoney(preview.unit_cost)}{preview.lines_with_previous_cost > 0 ? `, dont ${preview.lines_with_previous_cost} qui avaient déjà un coût` : ""}.</p>
              <p className="mt-1 text-ink-soft">
                Contribution de ces commandes : {formatMoney(preview.contribution_before.known)}{preview.contribution_before.unknown_orders ? ` (+ ${preview.contribution_before.unknown_orders} incomplète(s))` : ""} → {formatMoney(preview.contribution_after.known)}{preview.contribution_after.unknown_orders ? ` (+ ${preview.contribution_after.unknown_orders} incomplète(s))` : ""}.
              </p>
              {preview.orders_becoming_complete > 0 && <p className="mt-1 text-positive">{preview.orders_becoming_complete} commande(s) deviendront complètes.</p>}
              <div className="mt-3 flex gap-2">
                <Button onClick={confirm} loading={busy}>Confirmer l&apos;application</Button>
                <Button variant="secondary" onClick={() => setPreview(null)}>Annuler</Button>
              </div>
            </>
          )}
        </div>
      )}
    </Card>
  );
}
