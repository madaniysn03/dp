"use client";

import { ScopedLink, useScope } from "@/lib/scope";
import { ArrowLeft } from "lucide-react";
import { useState } from "react";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { MoneyText } from "@/components/ui/metric";
import { ErrorBlock, LoadingBlock } from "@/components/ui/states";
import { api, ApiError } from "@/lib/api";
import { formatMoney } from "@/lib/format";
import { COST_LABEL, missingLabel, PROVENANCE_LABEL, STATUS_LABEL, STATUS_TONE } from "@/lib/labels";
import { moneyToInput, parseMoneyInput } from "@/lib/money-input";
import type { OrderStatus, Store } from "@/lib/types";
import { useApi } from "@/lib/use-api";

type CostEntry = { value: string | null; provenance: string; default_snapshot: string | null };
type Line = {
  id: string; line_id: string; product_id: string; sku: string; name: string | null; quantity: number;
  unit_sale_price: string; line_discount: string; unit_cost_snapshot: string | null; lost_quantity: number | null;
  realized_net_revenue: string | null; product_cost: string | null; contribution_before_ads: string | null;
};
type OrderDetail = {
  id: string; source: string; external_order_id: string; created_at: string; status: OrderStatus; raw_status: string | null;
  carrier: string | null; tracking_id: string | null; channel: string | null; campaign_key: string | null;
  potential_amount: string; realized_net_revenue: string | null; direct_cost: string | null; known_direct_cost: string;
  contribution_before_ads: string | null; complete: boolean; missing: string[]; anomalies: string[];
  discount: string; shipping_charge: string; refund_amount: string | null; refund_provenance: string;
  costs: Record<string, CostEntry>; product_cost: string | null; line_items: Line[];
  status_events: { raw_status: string | null; status: string; event_at: string | null; source: string; created_at: string }[];
  cod: { collected_amount: string | null; withheld_fees: string | null; other_withholdings: string | null } | null;
  manual_overrides: { entity_type: string; field: string; reason: string | null; updated_at: string }[];
};

const ANOMALY: Record<string, string> = {
  UNKNOWN_STATUS: "Statut inconnu : le CA ne peut pas être reconnu.",
  REFUND_EXCEEDS_DUE: "Le remboursement dépasse le montant dû.",
  MISSING_PRODUCT_COST: "Coût produit manquant.",
};

function dt(iso: string | null, tz: string) {
  return iso ? new Intl.DateTimeFormat("fr-MA", { dateStyle: "medium", timeStyle: "short", timeZone: tz }).format(new Date(iso)) : "—";
}

export function OrderDetailView({ store, orderId }: { store: Store; orderId: string }) {
  const { readOnly } = useScope();
  const { data, error, reload } = useApi<OrderDetail>(`/stores/${store.id}/orders/${orderId}`);
  const [editing, setEditing] = useState(false);
  const [override, setOverride] = useState<OrderDetail | null>(null);
  const o = override ?? data;

  if (error) return <ErrorBlock message={error} onRetry={reload} />;
  if (!o) return <LoadingBlock label="Chargement de la commande" rows={5} />;
  return (
    <div className="mx-auto flex max-w-6xl flex-col gap-5">
      <ScopedLink href="/app/orders" className="inline-flex items-center gap-1 text-sm text-accent hover:underline"><ArrowLeft className="size-4" aria-hidden /> Commandes</ScopedLink>
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="flex flex-wrap items-center gap-2 text-xl font-semibold">
            Commande {o.external_order_id} <Badge tone={STATUS_TONE[o.status]}>{STATUS_LABEL[o.status]}</Badge>
          </h1>
          <p className="mt-1 text-sm text-ink-muted">
            {o.source} · créée le {dt(o.created_at, store.timezone)}{o.raw_status ? ` · statut source « ${o.raw_status} »` : ""}
            {o.carrier ? ` · ${o.carrier}` : ""}{o.tracking_id ? ` · suivi ${o.tracking_id}` : ""}
          </p>
        </div>
        {!editing && !readOnly && <Button variant="secondary" onClick={() => setEditing(true)}>Corriger</Button>}
      </header>

      {!o.complete && (
        <Alert variant="warning" title="Contribution incomplète">
          Données manquantes : {o.missing.map(missingLabel).join(", ")}. Coûts connus à ce stade : <MoneyText value={o.known_direct_cost} />.
        </Alert>
      )}
      {o.anomalies.filter((a) => ANOMALY[a]).map((a) => <Alert key={a} variant="warning">{ANOMALY[a]}</Alert>)}

      {editing && (
        <CorrectionForm store={store} order={o} onCancel={() => setEditing(false)} onSaved={(n) => { setOverride(n); setEditing(false); }} />
      )}

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
        <Card className="p-5 lg:col-span-2">
          <h2 className="text-sm font-semibold">Calcul</h2>
          <table className="mt-3 w-full text-sm">
            <tbody>
              <Row label="Montant dû par le client" value={o.potential_amount} note={`remise commande ${formatMoney(o.discount)} · livraison facturée ${formatMoney(o.shipping_charge)}`} />
              <Row label="Remboursement" value={o.refund_amount} note={PROVENANCE_LABEL[o.refund_provenance] ?? o.refund_provenance} />
              <Row label="CA net réalisé" value={o.realized_net_revenue} strong />
              <Row label={COST_LABEL.product_cost} value={o.product_cost} negative />
              {Object.entries(o.costs).map(([k, c]) => (
                <Row key={k} label={COST_LABEL[k] ?? k} value={c.value} negative
                  note={`${PROVENANCE_LABEL[c.provenance] ?? c.provenance}${c.provenance === "DEFAULT" && c.default_snapshot ? ` (figé à ${formatMoney(c.default_snapshot)})` : ""}`} />
              ))}
              <Row label="Contribution avant publicité" value={o.contribution_before_ads} strong signed />
            </tbody>
          </table>
        </Card>
        <Card className="p-5">
          <h2 className="text-sm font-semibold">Historique des statuts</h2>
          <ol className="mt-3 flex flex-col gap-2 text-sm">
            {o.status_events.map((e, i) => (
              <li key={i} className="border-l-2 border-line pl-3">
                <span className="font-medium">{STATUS_LABEL[e.status as OrderStatus] ?? e.status}</span>
                {e.raw_status && <span className="text-ink-muted"> · « {e.raw_status} »</span>}
                <span className="block text-xs text-ink-muted">{dt(e.event_at ?? e.created_at, store.timezone)} · {e.source === "IMPORT" ? "import" : e.source.toLowerCase()}</span>
              </li>
            ))}
          </ol>
          {o.cod && (
            <>
              <h2 className="mt-5 text-sm font-semibold">Encaissement (trésorerie)</h2>
              <p className="text-xs text-ink-muted">Informatif : n&apos;entre pas dans la contribution.</p>
              <dl className="mt-2 grid grid-cols-2 gap-1 text-sm">
                <dt className="text-ink-soft">Collecté</dt><dd className="text-right"><MoneyText value={o.cod.collected_amount} /></dd>
                <dt className="text-ink-soft">Frais retenus</dt><dd className="text-right"><MoneyText value={o.cod.withheld_fees} /></dd>
              </dl>
            </>
          )}
          {o.manual_overrides.length > 0 && (
            <>
              <h2 className="mt-5 text-sm font-semibold">Corrections manuelles</h2>
              <ul className="mt-2 flex flex-col gap-1 text-xs text-ink-soft">
                {o.manual_overrides.map((m, i) => (
                  <li key={i}>{m.field === "lost_quantity" ? "Quantité perdue" : missingLabel(m.field)} — {dt(m.updated_at, store.timezone)}{m.reason ? ` · ${m.reason}` : ""}</li>
                ))}
              </ul>
              <p className="mt-1 text-xs text-ink-muted">Protégées : un import ne les écrase pas sans votre accord.</p>
            </>
          )}
        </Card>
      </div>

      <Card className="p-0">
        <h2 className="px-5 pt-4 text-sm font-semibold">Lignes</h2>
        <div role="region" aria-label="Lignes de la commande (défilement horizontal)" tabIndex={0} className="mt-2 overflow-x-auto">
          <table className="w-full min-w-[760px] text-sm">
            <thead className="bg-canvas text-left text-xs text-ink-muted">
              <tr>
                <th scope="col" className="px-4 py-2 font-medium">Produit</th>
                <th scope="col" className="px-4 py-2 text-right font-medium">Qté</th>
                <th scope="col" className="px-4 py-2 text-right font-medium">Prix unitaire</th>
                <th scope="col" className="px-4 py-2 text-right font-medium">Coût unitaire figé</th>
                <th scope="col" className="px-4 py-2 text-right font-medium">Qté perdue</th>
                <th scope="col" className="px-4 py-2 text-right font-medium">CA réparti</th>
                <th scope="col" className="px-4 py-2 text-right font-medium">Contribution</th>
              </tr>
            </thead>
            <tbody>
              {o.line_items.map((l) => (
                <tr key={l.id} className="border-t border-line">
                  <td className="px-4 py-2">
                    <ScopedLink href={`/app/products/${l.product_id}`} className="font-medium text-accent hover:underline">{l.sku}</ScopedLink>
                    {l.name && <span className="block text-xs text-ink-muted">{l.name}</span>}
                  </td>
                  <td className="tabular px-4 py-2 text-right">{l.quantity}</td>
                  <td className="px-4 py-2 text-right"><MoneyText value={l.unit_sale_price} /></td>
                  <td className="px-4 py-2 text-right"><MoneyText value={l.unit_cost_snapshot} /></td>
                  <td className="tabular px-4 py-2 text-right">{l.lost_quantity ?? "—"}</td>
                  <td className="px-4 py-2 text-right"><MoneyText value={l.realized_net_revenue} /></td>
                  <td className="px-4 py-2 text-right"><MoneyText value={l.contribution_before_ads} signed /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}

function Row({ label, value, note, strong, negative, signed }: { label: string; value: string | null; note?: string; strong?: boolean; negative?: boolean; signed?: boolean }) {
  return (
    <tr className={strong ? "border-t border-line-strong font-semibold" : "border-t border-line"}>
      <th scope="row" className="py-2 text-left font-normal">
        <span className={strong ? "font-semibold" : "text-ink-soft"}>{negative ? "− " : ""}{label}</span>
        {note && <span className="block text-xs text-ink-muted">{note}</span>}
      </th>
      <td className="py-2 text-right align-top"><MoneyText value={value} signed={signed} /></td>
    </tr>
  );
}

function CorrectionForm({ store, order, onCancel, onSaved }: { store: Store; order: OrderDetail; onCancel: () => void; onSaved: (o: OrderDetail) => void }) {
  const refundShown = order.refund_provenance === "ASSUMED_ZERO" ? null : order.refund_amount;
  const [refund, setRefund] = useState(moneyToInput(refundShown));
  const [costs, setCosts] = useState<Record<string, string>>(
    Object.fromEntries(Object.entries(order.costs).map(([k, c]) => [k, c.provenance === "NOT_APPLICABLE" ? "" : moneyToInput(c.value)])),
  );
  const [lost, setLost] = useState<Record<string, string>>(Object.fromEntries(order.line_items.map((l) => [l.line_id, l.lost_quantity === null ? "" : String(l.lost_quantity)])));
  const [reason, setReason] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const recovered = order.status === "REFUSED" || order.status === "RETURNED";

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const errs: Record<string, string> = {};
    const body: { refund_amount?: string | null; costs: Record<string, string | null>; lines: { line_id: string; lost_quantity: number | null }[]; reason?: string } = { costs: {}, lines: [] };
    if (order.status === "DELIVERED" || order.status === "RETURNED") {
      const r = parseMoneyInput(refund);
      if (!r.ok) errs.refund_amount = r.error;
      else if (r.value !== refundShown) body.refund_amount = r.value;
    }
    for (const [k, c] of Object.entries(order.costs)) {
      const r = parseMoneyInput(costs[k]);
      const initial = c.provenance === "NOT_APPLICABLE" ? "" : moneyToInput(c.value);
      if (!r.ok) errs[`costs.${k}`] = r.error;
      else if (costs[k] !== initial) body.costs[k] = r.value;
    }
    for (const l of order.line_items) {
      const v = lost[l.line_id].trim();
      const initial = l.lost_quantity === null ? "" : String(l.lost_quantity);
      if (v === initial) continue;
      if (v !== "" && (!/^\d+$/.test(v) || Number(v) > l.quantity)) errs[`lines.${l.line_id}.lost_quantity`] = `Entier entre 0 et ${l.quantity}.`;
      else body.lines.push({ line_id: l.line_id, lost_quantity: v === "" ? null : Number(v) });
    }
    setErrors(errs);
    if (Object.keys(errs).length) return;
    if (reason.trim()) body.reason = reason.trim();
    setSaving(true);
    setFormError(null);
    try {
      onSaved(await api<OrderDetail>(`/stores/${store.id}/orders/${order.id}`, { method: "PATCH", body }));
    } catch (err) {
      if (err instanceof ApiError) {
        setFormError(err.message);
        setErrors(Object.fromEntries(err.fieldErrors.map((f) => [f.field, f.message])));
      } else setFormError("Erreur inattendue.");
    } finally {
      setSaving(false);
    }
  }

  const input = (id: string, label: string, value: string, set: (v: string) => void, hint?: string) => (
    <div key={id} className="flex flex-col gap-1">
      <label htmlFor={id} className="text-sm font-medium">{label}</label>
      <input id={id} inputMode="decimal" value={value} onChange={(e) => set(e.target.value)} placeholder="inconnu"
        aria-invalid={errors[id] ? true : undefined} aria-describedby={`${id}-msg`}
        className={`h-10 rounded-lg border bg-surface px-3 text-sm ${errors[id] ? "border-negative" : "border-line-strong"}`} />
      <p id={`${id}-msg`} className={`text-xs ${errors[id] ? "text-negative" : "text-ink-muted"}`}>{errors[id] ?? hint ?? ""}</p>
    </div>
  );

  return (
    <Card className="p-5">
      <form onSubmit={submit} noValidate className="flex flex-col gap-4">
        <div>
          <h2 className="text-sm font-semibold">Corriger la commande</h2>
          <p className="text-xs text-ink-muted">Champ vide = inconnu (jamais compté comme 0). Saisissez 0 pour un montant nul confirmé. Les champs corrigés sont protégés des imports.</p>
        </div>
        {formError && <Alert variant="error">{formError}</Alert>}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {(order.status === "DELIVERED" || order.status === "RETURNED") &&
            input("refund_amount", "Remboursement (DH)", refund, setRefund, order.refund_provenance === "ASSUMED_ZERO" ? "Actuellement 0 présumé par le paramètre boutique." : undefined)}
          {Object.entries(order.costs).map(([k, c]) =>
            input(`costs.${k}`, `${COST_LABEL[k]} (DH)`, costs[k], (v) => setCosts({ ...costs, [k]: v }),
              c.provenance === "NOT_APPLICABLE" ? "Non applicable à ce statut si vide." : c.provenance === "DEFAULT" ? "Tarif par défaut figé ; vider le rend inconnu." : undefined),
          )}
          {recovered && order.line_items.map((l) =>
            input(`lines.${l.line_id}.lost_quantity`, `Unités perdues — ${l.sku} (sur ${l.quantity})`, lost[l.line_id], (v) => setLost({ ...lost, [l.line_id]: v }), "0 si la marchandise est revenue intacte."),
          )}
        </div>
        <div className="flex flex-col gap-1">
          <label htmlFor="reason" className="text-sm font-medium">Motif (facultatif)</label>
          <input id="reason" value={reason} onChange={(e) => setReason(e.target.value)} maxLength={500} className="h-10 rounded-lg border border-line-strong bg-surface px-3 text-sm" />
        </div>
        <div className="flex gap-3">
          <Button type="submit" loading={saving}>Enregistrer</Button>
          <Button type="button" variant="secondary" onClick={onCancel}>Annuler</Button>
        </div>
      </form>
    </Card>
  );
}
