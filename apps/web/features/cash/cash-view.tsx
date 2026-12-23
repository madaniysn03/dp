"use client";

import { ScopedLink, useScope } from "@/lib/scope";
import clsx from "clsx";
import { Download } from "lucide-react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { PeriodPicker } from "@/components/app/period-picker";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { MoneyText } from "@/components/ui/metric";
import { EmptyBlock, ErrorBlock, LoadingBlock } from "@/components/ui/states";
import { api, ApiError, download } from "@/lib/api";
import { formatMoney } from "@/lib/format";
import { STATUS_LABEL } from "@/lib/labels";
import { parseMoneyInput } from "@/lib/money-input";
import { formatDay, periodFromParams, periodQuery } from "@/lib/period";
import type { OrderStatus, Store } from "@/lib/types";
import { useApi } from "@/lib/use-api";

type Rec = { id: string; external_order_id: string; created_at: string; status: OrderStatus; carrier: string | null; expected: string | null; expected_basis: string; collected_amount: string | null; withheld_fees: string | null; received: string; balance: string | null; state: string };
type SettlementRow = { id: string; carrier: string; external_reference: string; received_at: string; received_amount: string; allocated: string; unallocated: string; allocations: number; note: string | null; origin: string };
type Cash = {
  orders: { count: number; by_state: Record<string, number>; expected: { value: string | null; known_subtotal: string; unknown_orders: number; estimated_orders: number }; received: string; balance: { value: string | null; known_subtotal: string }; items: Rec[]; items_total: number };
  settlements: SettlementRow[]; settlements_total: string; unallocated_all_time: string;
};
type SettlementDetail = SettlementRow & { allocations: { id: string; external_order_id: string; order_id: string; amount: string; is_correction: boolean; note: string | null; created_at: string; origin: string }[] };

const STATE: Record<string, { label: string; tone: "positive" | "warning" | "negative" | "neutral" | "accent" }> = {
  RAPPROCHE: { label: "Rapproché", tone: "positive" },
  PARTIEL: { label: "Partiel", tone: "accent" },
  NON_RAPPROCHE: { label: "Non rapproché", tone: "neutral" },
  ECART: { label: "Écart", tone: "negative" },
  INCONNU: { label: "Inconnu", tone: "warning" },
};
const BASIS: Record<string, string> = { OVERRIDE: "saisi", COLLECTED: "collecté − retenues", ESTIMATED: "estimé", UNKNOWN: "inconnu" };

export function CashView({ store }: { store: Store }) {
  const { readOnly } = useScope();
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const period = periodFromParams(params, store.timezone);
  const state = params.get("state");
  const pq = periodQuery(period);
  const { data, stale, error, loading, reload } = useApi<Cash>(`/stores/${store.id}/cash?${pq}${state ? `&state=${state}` : ""}`);
  const d = data ?? stale;
  const [openId, setOpenId] = useState<string | null>(null);

  function setState(s: string | null) {
    const next = new URLSearchParams(params);
    if (s) next.set("state", s);
    else next.delete("state");
    router.replace(`${pathname}?${next}`, { scroll: false });
  }

  return (
    <div className="mx-auto flex max-w-7xl flex-col gap-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold">Trésorerie COD</h1>
          <p className="mt-1 text-sm text-ink-muted">Encaissements attendus et versements reçus. <strong>N&apos;affecte jamais le résultat</strong> : un versement n&apos;est pas un revenu supplémentaire.</p>
        </div>
        <div className="flex flex-wrap items-end gap-2">
          <PeriodPicker timeZone={store.timezone} />
          {!readOnly && <Button variant="secondary" className="h-9" onClick={() => download(`/stores/${store.id}/exports/cash.csv?${pq}`, `tresorerie-${period.start}_${period.end}.csv`)}><Download className="size-4" aria-hidden /> Rapprochement CSV</Button>}
          {!readOnly && <Button variant="secondary" className="h-9" onClick={() => download(`/stores/${store.id}/exports/settlements.csv?${pq}`, `versements-${period.start}_${period.end}.csv`)}><Download className="size-4" aria-hidden /> Versements CSV</Button>}
        </div>
      </header>
      {error && <ErrorBlock message={error} onRetry={reload} />}
      {!d && !error && <LoadingBlock rows={4} />}
      {d && (
        <div className={clsx("flex flex-col gap-6", loading && "opacity-60")} aria-busy={loading}>
          <dl className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <Tile label="Attendu des commandes de la période" value={d.orders.expected.value} partial={d.orders.expected.value === null ? d.orders.expected.known_subtotal : null}
              hint={d.orders.expected.estimated_orders ? `${d.orders.expected.estimated_orders} commande(s) estimée(s) : frais retenus inconnus ou montant non collecté` : undefined} />
            <Tile label="Reçu et alloué à ces commandes" value={d.orders.received} />
            <Tile label="Reste à recevoir" value={d.orders.balance.value} partial={d.orders.balance.value === null ? d.orders.balance.known_subtotal : null} />
            <Tile label="Versements non alloués (tous)" value={d.unallocated_all_time} hint="Argent reçu, pas encore rattaché à des commandes." />
          </dl>

          <section aria-labelledby="settlements-title" className="flex flex-col gap-3">
            <div className="flex flex-wrap items-end justify-between gap-2">
              <h2 id="settlements-title" className="text-base font-semibold">Versements reçus sur la période ({formatMoney(d.settlements_total)})</h2>
            </div>
            {!readOnly && <NewSettlement store={store} onCreated={reload} />}
            {d.settlements.length === 0 ? (
              <EmptyBlock title="Aucun versement sur la période." />
            ) : (
              <div role="region" aria-label="Encaissements par commande (défilement horizontal)" tabIndex={0} className="overflow-x-auto rounded-[--radius-card] border border-line bg-surface">
                <table className="w-full min-w-[720px] text-sm">
                  <thead className="bg-canvas text-left text-xs text-ink-muted">
                    <tr>
                      {["Reçu le", "Transporteur", "Référence", "Montant", "Alloué", "Non alloué", ""].map((h, i) => <th key={i} scope="col" className={clsx("px-3 py-2 font-medium", i >= 3 && i <= 5 && "text-right")}>{h}</th>)}
                    </tr>
                  </thead>
                  <tbody>
                    {d.settlements.map((s) => (
                      <SettlementRows key={s.id} s={s} store={store} open={openId === s.id} onToggle={() => setOpenId(openId === s.id ? null : s.id)} onChanged={reload} />
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          <section aria-labelledby="rec-title" className="flex flex-col gap-3">
            <h2 id="rec-title" className="text-base font-semibold">Rapprochement par commande</h2>
            <div className="flex flex-wrap gap-2" role="group" aria-label="Filtrer par état">
              <Chip active={!state} onClick={() => setState(null)}>Tous ({d.orders.count})</Chip>
              {Object.entries(d.orders.by_state).map(([k, n]) => (
                <Chip key={k} active={state === k} onClick={() => setState(k)} disabled={n === 0}>{STATE[k].label} ({n})</Chip>
              ))}
            </div>
            {d.orders.items.length === 0 ? (
              <EmptyBlock title="Aucune commande suivie en trésorerie sur la période." />
            ) : (
              <div role="region" aria-label="Versements (défilement horizontal)" tabIndex={0} className="overflow-x-auto rounded-[--radius-card] border border-line bg-surface">
                <table className="w-full min-w-[820px] text-sm">
                  <thead className="bg-canvas text-left text-xs text-ink-muted">
                    <tr>
                      {["Commande", "Statut", "Transporteur", "Attendu", "Reçu", "Solde", "État"].map((h, i) => <th key={h} scope="col" className={clsx("px-3 py-2 font-medium", i >= 3 && i <= 5 && "text-right")}>{h}</th>)}
                    </tr>
                  </thead>
                  <tbody>
                    {d.orders.items.map((r) => (
                      <tr key={r.id} className="border-t border-line align-top">
                        <td className="px-3 py-2"><ScopedLink href={`/app/orders/${r.id}`} className="font-medium text-accent hover:underline">{r.external_order_id}</ScopedLink></td>
                        <td className="px-3 py-2">{STATUS_LABEL[r.status]}</td>
                        <td className="px-3 py-2 text-ink-soft">{r.carrier ?? "—"}</td>
                        <td className="px-3 py-2 text-right"><MoneyText value={r.expected} /><span className="block text-xs text-ink-muted">{BASIS[r.expected_basis]}</span></td>
                        <td className="px-3 py-2 text-right"><MoneyText value={r.received} /></td>
                        <td className="px-3 py-2 text-right"><MoneyText value={r.balance} signed /></td>
                        <td className="px-3 py-2"><Badge tone={STATE[r.state].tone}>{STATE[r.state].label}</Badge></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                {d.orders.items_total > d.orders.items.length && <p className="p-3 text-xs text-ink-muted">500 premières commandes sur {d.orders.items_total} ; utilisez l&apos;export CSV.</p>}
              </div>
            )}
          </section>
        </div>
      )}
    </div>
  );
}

function Tile({ label, value, partial, hint }: { label: string; value: string | null; partial?: string | null; hint?: string }) {
  return (
    <div className="rounded-[--radius-card] border border-line bg-surface p-4">
      <dt className="text-xs font-medium text-ink-muted">{label}</dt>
      <dd className="mt-1">
        <span className="tabular text-xl font-semibold"><MoneyText value={value} /></span>
        {value === null && partial != null && <span className="block text-xs text-warning">Incomplet — connu : {formatMoney(partial)}</span>}
        {hint && <span className="mt-1 block text-xs text-ink-muted">{hint}</span>}
      </dd>
    </div>
  );
}

function Chip({ active, onClick, disabled, children }: { active: boolean; onClick: () => void; disabled?: boolean; children: React.ReactNode }) {
  return (
    <button type="button" onClick={onClick} aria-pressed={active} disabled={disabled && !active}
      className={clsx("rounded-full border px-3 py-1 text-xs font-medium disabled:opacity-50", active ? "border-accent bg-accent-soft text-accent" : "border-line-strong text-ink-soft hover:bg-canvas")}>
      {children}
    </button>
  );
}

function SettlementRows({ s, store, open, onToggle, onChanged }: { s: SettlementRow; store: Store; open: boolean; onToggle: () => void; onChanged: () => void }) {
  return (
    <>
      <tr className="border-t border-line">
        <td className="whitespace-nowrap px-3 py-2">{formatDay(s.received_at)}</td>
        <td className="px-3 py-2">{s.carrier}</td>
        <td className="px-3 py-2">{s.external_reference}{s.note && <span className="block text-xs text-ink-muted">{s.note}</span>}</td>
        <td className="px-3 py-2 text-right"><MoneyText value={s.received_amount} /></td>
        <td className="px-3 py-2 text-right"><MoneyText value={s.allocated} /></td>
        <td className="px-3 py-2 text-right">{s.unallocated !== "0.00" ? <span className="font-medium text-warning"><MoneyText value={s.unallocated} /></span> : <MoneyText value={s.unallocated} />}</td>
        <td className="px-3 py-2 text-right"><Button variant="ghost" className="h-8 px-2" aria-expanded={open} onClick={onToggle}>{open ? "Fermer" : `Allocations (${s.allocations})`}</Button></td>
      </tr>
      {open && (
        <tr className="bg-canvas/60">
          <td colSpan={7} className="px-3 py-3"><SettlementPanel id={s.id} store={store} onChanged={onChanged} /></td>
        </tr>
      )}
    </>
  );
}

function SettlementPanel({ id, store, onChanged }: { id: string; store: Store; onChanged: () => void }) {
  const { readOnly } = useScope();
  const { data, error, reload } = useApi<SettlementDetail>(`/stores/${store.id}/settlements/${id}`);
  const [order, setOrder] = useState("");
  const [amount, setAmount] = useState("");
  const [correction, setCorrection] = useState(false);
  const [note, setNote] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const errs: Record<string, string> = {};
    const neg = correction && amount.trim().startsWith("-");
    const m = parseMoneyInput(neg ? amount.trim().slice(1) : amount);
    if (!order.trim()) errs.order = "Identifiant de commande obligatoire.";
    if (!m.ok) errs.amount = m.error;
    else if (m.value === null) errs.amount = "Montant obligatoire.";
    if (correction && !note.trim()) errs.note = "Une correction doit être justifiée.";
    setErrors(errs);
    if (Object.keys(errs).length || !m.ok || m.value === null) return;
    setBusy(true);
    setFormError(null);
    try {
      await api(`/stores/${store.id}/settlements/${id}/allocations`, { method: "POST", body: { order: order.trim(), amount: neg ? `-${m.value}` : m.value, is_correction: correction, note: note.trim() || null } });
      setOrder("");
      setAmount("");
      setNote("");
      setCorrection(false);
      reload();
      onChanged();
    } catch (err) {
      if (err instanceof ApiError) {
        setFormError(err.message);
        setErrors(Object.fromEntries(err.fieldErrors.map((f) => [f.field, f.message])));
      } else setFormError("Erreur inattendue.");
    } finally {
      setBusy(false);
    }
  }

  if (error) return <ErrorBlock message={error} onRetry={reload} />;
  if (!data) return <LoadingBlock rows={1} />;
  return (
    <div className="flex flex-col gap-3">
      {data.allocations.length > 0 ? (
        <ul className="flex flex-col gap-1 text-sm">
          {data.allocations.map((a) => (
            <li key={a.id} className="flex flex-wrap justify-between gap-2">
              <span><ScopedLink href={`/app/orders/${a.order_id}`} className="text-accent hover:underline">{a.external_order_id}</ScopedLink>{a.is_correction && <Badge tone="warning">correction</Badge>}{a.note && <span className="text-xs text-ink-muted"> · {a.note}</span>}</span>
              <MoneyText value={a.amount} signed />
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-sm text-ink-muted">Aucune allocation.</p>
      )}
      {readOnly ? null : data.unallocated !== "0.00" || correction ? (
        <form onSubmit={submit} noValidate className="flex flex-col gap-2 rounded-lg border border-line bg-surface p-3">
          <p className="text-xs text-ink-muted">Disponible : {formatMoney(data.unallocated)}. Une allocation ne peut pas dépasser le montant disponible.</p>
          {formError && <Alert variant="error">{formError}</Alert>}
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
            <Field label="Commande (identifiant)" value={order} error={errors.order} onChange={(e) => setOrder(e.target.value)} maxLength={120} />
            <Field label="Montant (DH)" inputMode="decimal" value={amount} error={errors.amount} onChange={(e) => setAmount(e.target.value)} hint={correction ? "Négatif autorisé (ex. -30)" : undefined} />
            <Field label="Note" value={note} error={errors.note} onChange={(e) => setNote(e.target.value)} maxLength={500} />
          </div>
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={correction} onChange={(e) => setCorrection(e.target.checked)} className="accent-[--color-accent]" /> Correction (montant négatif, note obligatoire)</label>
          <div><Button type="submit" variant="secondary" loading={busy}>Allouer</Button></div>
        </form>
      ) : (
        <p className="text-xs text-ink-muted">Versement entièrement alloué. <button className="text-accent hover:underline" onClick={() => setCorrection(true)}>Saisir une correction</button></p>
      )}
    </div>
  );
}

function NewSettlement({ store, onCreated }: { store: Store; onCreated: () => void }) {
  const [f, setF] = useState({ carrier: "", external_reference: "", received_at: "", amount: "", note: "" });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const errs: Record<string, string> = {};
    if (!f.carrier.trim()) errs.carrier = "Obligatoire.";
    if (!f.external_reference.trim()) errs.external_reference = "Obligatoire.";
    if (!f.received_at) errs.received_at = "Obligatoire.";
    const m = parseMoneyInput(f.amount);
    if (!m.ok) errs.amount = m.error;
    else if (m.value === null) errs.amount = "Obligatoire.";
    setErrors(errs);
    if (Object.keys(errs).length || !m.ok) return;
    setBusy(true);
    setFormError(null);
    try {
      await api(`/stores/${store.id}/settlements`, { method: "POST", body: { carrier: f.carrier.trim(), external_reference: f.external_reference.trim(), received_at: f.received_at, received_amount: m.value, note: f.note.trim() || null } });
      setF({ carrier: f.carrier, external_reference: "", received_at: "", amount: "", note: "" });
      onCreated();
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message : "Erreur inattendue.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <details className="rounded-[--radius-card] border border-line bg-surface p-4">
      <summary className="cursor-pointer py-1 text-sm font-semibold">Saisir un versement</summary>
      <form onSubmit={submit} noValidate className="mt-3 flex flex-col gap-3">
        {formError && <Alert variant="error">{formError}</Alert>}
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
          <Field label="Transporteur" value={f.carrier} error={errors.carrier} maxLength={120} onChange={(e) => setF({ ...f, carrier: e.target.value })} />
          <Field label="Référence du virement" value={f.external_reference} error={errors.external_reference} maxLength={120} onChange={(e) => setF({ ...f, external_reference: e.target.value })} />
          <Field label="Reçu le" type="date" value={f.received_at} error={errors.received_at} onChange={(e) => setF({ ...f, received_at: e.target.value })} />
          <Field label="Montant reçu (DH)" inputMode="decimal" value={f.amount} error={errors.amount} onChange={(e) => setF({ ...f, amount: e.target.value })} />
          <Field label="Note" value={f.note} maxLength={500} onChange={(e) => setF({ ...f, note: e.target.value })} />
        </div>
        <div><Button type="submit" loading={busy}>Enregistrer le versement</Button></div>
      </form>
    </details>
  );
}
