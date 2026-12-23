"use client";

import clsx from "clsx";
import { Download, Trash2 } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useState } from "react";
import { PeriodPicker } from "@/components/app/period-picker";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { MoneyText } from "@/components/ui/metric";
import { Select } from "@/components/ui/select";
import { EmptyBlock, ErrorBlock, LoadingBlock } from "@/components/ui/states";
import { api, ApiError, download } from "@/lib/api";
import { moneyToInput, parseMoneyInput } from "@/lib/money-input";
import { formatDay, periodFromParams, periodQuery } from "@/lib/period";
import type { Store } from "@/lib/types";
import { useApi } from "@/lib/use-api";
import { formatMoney } from "@/lib/format";

type Spend = { id: string; spend_date: string; channel: string; campaign_key: string; sku: string | null; source_reference: string | null; amount: string; origin: "IMPORT" | "MANUAL" };
type Coverage = { id: string; start: string; end: string; status: string; confirmed_at: string; invalidated_at: string | null; invalidation_reason: string | null };
type AdList = {
  items: Spend[]; count: number; truncated: boolean; total: string; unallocated: string;
  by_channel: { channel: string; amount: string }[]; by_campaign: { channel: string; campaign_key: string; amount: string }[];
  coverage: { state: string }; coverage_history: Coverage[];
};

export const CHANNEL_LABEL: Record<string, string> = { META: "Meta", TIKTOK: "TikTok", GOOGLE: "Google", OTHER: "Autre" };
const COVERAGE_LABEL: Record<string, string> = { CONFIRMED_COMPLETE: "Dépenses complètes", CONFIRMED_NONE: "Aucune dépense", UNCONFIRMED: "Non confirmée" };

export function AdsView({ store }: { store: Store }) {
  const params = useSearchParams();
  const period = periodFromParams(params, store.timezone);
  const { data, stale, error, loading, reload } = useApi<AdList>(`/stores/${store.id}/ad-spend?${periodQuery(period)}`);
  const d = data ?? stale;
  const [busy, setBusy] = useState<string | null>(null);
  const [msg, setMsg] = useState<{ kind: "success" | "error"; text: string } | null>(null);

  async function act(key: string, fn: () => Promise<unknown>, ok: string) {
    setBusy(key);
    setMsg(null);
    try {
      await fn();
      setMsg({ kind: "success", text: ok });
      reload();
    } catch (e) {
      setMsg({ kind: "error", text: e instanceof ApiError ? e.message : "Erreur inattendue." });
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="mx-auto flex max-w-7xl flex-col gap-5">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold">Publicité</h1>
          <p className="mt-1 text-sm text-ink-muted">Dépenses du {formatDay(period.start)} au {formatDay(period.end)}. Aucune répartition automatique entre produits.</p>
        </div>
        <div className="flex flex-wrap items-end gap-2">
          <PeriodPicker timeZone={store.timezone} />
          <Button variant="secondary" className="h-9" onClick={() => download(`/stores/${store.id}/exports/ad-spend.csv?${periodQuery(period)}`, `publicite-${period.start}_${period.end}.csv`)}>
            <Download className="size-4" aria-hidden /> CSV
          </Button>
        </div>
      </header>
      {msg && <Alert variant={msg.kind}>{msg.text}</Alert>}
      {error && <ErrorBlock message={error} onRetry={reload} />}
      {!d && !error && <LoadingBlock rows={4} />}
      {d && (
        <div className={clsx("flex flex-col gap-5", loading && "opacity-60")} aria-busy={loading}>
          <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
            <Card className="p-5">
              <h2 className="text-sm font-semibold">Total de la période</h2>
              <p className="tabular mt-2 text-2xl font-semibold"><MoneyText value={d.total} /></p>
              <p className="mt-1 text-xs text-ink-muted">dont non alloué à un produit : <MoneyText value={d.unallocated} /></p>
              <ul className="mt-3 flex flex-col gap-1 text-sm">
                {d.by_channel.map((c) => (
                  <li key={c.channel} className="flex justify-between"><span className="text-ink-soft">{CHANNEL_LABEL[c.channel]}</span><MoneyText value={c.amount} /></li>
                ))}
              </ul>
            </Card>
            <Card className="p-5 lg:col-span-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-sm font-semibold">Exhaustivité de la période</h2>
                <Badge tone={d.coverage.state === "UNCONFIRMED" ? "warning" : "positive"}>{COVERAGE_LABEL[d.coverage.state]}</Badge>
              </div>
              <p className="mt-1 text-xs text-ink-muted">Le résultat après publicité n&apos;est calculé que pour une période entièrement confirmée. Toute modification de dépense invalide la confirmation des jours concernés.</p>
              {d.coverage.state === "UNCONFIRMED" && (
                <div className="mt-3 flex flex-wrap gap-2">
                  <Button variant="secondary" className="h-8" loading={busy === "complete"} onClick={() => act("complete", () => api(`/stores/${store.id}/ad-coverage`, { method: "POST", body: { start: period.start, end: period.end, status: "CONFIRMED_COMPLETE" } }), "Période confirmée.")}>
                    Confirmer : dépenses complètes
                  </Button>
                  {d.total === "0.00" && (
                    <Button variant="secondary" className="h-8" loading={busy === "none"} onClick={() => act("none", () => api(`/stores/${store.id}/ad-coverage`, { method: "POST", body: { start: period.start, end: period.end, status: "CONFIRMED_NONE" } }), "Période confirmée sans dépense.")}>
                      Confirmer : aucune dépense
                    </Button>
                  )}
                </div>
              )}
              {d.coverage_history.length > 0 && (
                <ul className="mt-3 flex max-h-40 flex-col gap-1 overflow-auto text-xs">
                  {d.coverage_history.map((c) => (
                    <li key={c.id} className="flex flex-wrap items-center justify-between gap-2 border-t border-line pt-1">
                      <span>
                        {formatDay(c.start)} → {formatDay(c.end)} · {COVERAGE_LABEL[c.status]}
                        {c.invalidated_at && <span className="text-warning"> · invalidée{c.invalidation_reason ? ` (${c.invalidation_reason})` : ""}</span>}
                      </span>
                      {!c.invalidated_at && (
                        <button className="text-accent hover:underline" onClick={() => act(c.id, () => api(`/stores/${store.id}/ad-coverage/${c.id}/invalidate`, { method: "POST" }), "Confirmation annulée.")}>
                          Annuler
                        </button>
                      )}
                    </li>
                  ))}
                </ul>
              )}
            </Card>
          </div>
          <NewSpendForm store={store} onCreated={() => { setMsg({ kind: "success", text: "Dépense ajoutée." }); reload(); }} />
          {d.items.length === 0 ? (
            <EmptyBlock title="Aucune dépense sur la période.">Importez un export publicitaire ou saisissez une dépense.</EmptyBlock>
          ) : (
            <div role="region" aria-label="Dépenses publicitaires (défilement horizontal)" tabIndex={0} className="overflow-x-auto rounded-[--radius-card] border border-line bg-surface">
              <table className="w-full min-w-[720px] text-sm">
                <caption className="sr-only">Dépenses publicitaires</caption>
                <thead className="bg-canvas text-left text-xs text-ink-muted">
                  <tr>
                    {["Date", "Canal", "Campagne", "SKU", "Origine", "Montant", ""].map((h, i) => (
                      <th key={i} scope="col" className={clsx("px-3 py-2 font-medium", i === 5 && "text-right")}>{h}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {d.items.map((a) => <SpendRow key={a.id} a={a} store={store} onChanged={reload} onError={(t) => setMsg({ kind: "error", text: t })} />)}
                </tbody>
              </table>
              {d.truncated && <p className="p-3 text-xs text-ink-muted">1 000 premières lignes affichées sur {d.count} ; utilisez l&apos;export CSV.</p>}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function SpendRow({ a, store, onChanged, onError }: { a: Spend; store: Store; onChanged: () => void; onError: (t: string) => void }) {
  const [edit, setEdit] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  async function save() {
    const r = parseMoneyInput(edit ?? "");
    if (!r.ok || r.value === null) return onError(r.ok ? "Montant obligatoire." : r.error);
    setBusy(true);
    try {
      await api(`/stores/${store.id}/ad-spend/${a.id}`, { method: "PATCH", body: { amount: r.value } });
      setEdit(null);
      onChanged();
    } catch (e) {
      onError(e instanceof ApiError ? e.message : "Erreur inattendue.");
    } finally {
      setBusy(false);
    }
  }
  async function remove() {
    if (!window.confirm(`Supprimer la dépense ${CHANNEL_LABEL[a.channel]} « ${a.campaign_key} » du ${formatDay(a.spend_date)} ? Un réimport du fichier la recréera.`)) return;
    setBusy(true);
    try {
      await api(`/stores/${store.id}/ad-spend/${a.id}`, { method: "DELETE" });
      onChanged();
    } catch (e) {
      onError(e instanceof ApiError ? e.message : "Erreur inattendue.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <tr className="border-t border-line">
      <td className="whitespace-nowrap px-3 py-2">{formatDay(a.spend_date)}</td>
      <td className="px-3 py-2">{CHANNEL_LABEL[a.channel]}</td>
      <td className="max-w-56 truncate px-3 py-2" title={a.campaign_key}>{a.campaign_key}</td>
      <td className="px-3 py-2 text-ink-soft">{a.sku ?? "Non alloué"}</td>
      <td className="px-3 py-2"><Badge>{a.origin === "IMPORT" ? "Import" : "Saisie"}</Badge></td>
      <td className="px-3 py-2 text-right">
        {edit === null ? (
          <button className="tabular hover:text-accent hover:underline" onClick={() => setEdit(moneyToInput(a.amount))} aria-label={`${formatMoney(a.amount)}, modifier le montant`}>
            <MoneyText value={a.amount} />
          </button>
        ) : (
          <span className="inline-flex items-center gap-1">
            <input aria-label="Nouveau montant" inputMode="decimal" value={edit} onChange={(e) => setEdit(e.target.value)} className="h-8 w-24 rounded-md border border-line-strong px-2 text-right text-sm" />
            <Button className="h-8 px-2" loading={busy} onClick={save}>OK</Button>
            <Button variant="ghost" className="h-8 px-2" onClick={() => setEdit(null)}>Annuler</Button>
          </span>
        )}
      </td>
      <td className="px-3 py-2 text-right">
        <Button variant="ghost" className="h-8 px-2" onClick={remove} disabled={busy} aria-label="Supprimer la dépense"><Trash2 className="size-4" aria-hidden /></Button>
      </td>
    </tr>
  );
}

function NewSpendForm({ store, onCreated }: { store: Store; onCreated: () => void }) {
  const [f, setF] = useState({ spend_date: "", channel: "META", campaign_key: "", amount: "", sku: "" });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const errs: Record<string, string> = {};
    if (!f.spend_date) errs.spend_date = "Date obligatoire.";
    if (!f.campaign_key.trim()) errs.campaign_key = "Campagne obligatoire.";
    const m = parseMoneyInput(f.amount);
    if (!m.ok) errs.amount = m.error;
    else if (m.value === null) errs.amount = "Montant obligatoire.";
    setErrors(errs);
    if (Object.keys(errs).length || !m.ok) return;
    setBusy(true);
    setFormError(null);
    try {
      await api(`/stores/${store.id}/ad-spend`, { method: "POST", body: { ...f, campaign_key: f.campaign_key.trim(), amount: m.value, sku: f.sku.trim() || null } });
      setF({ ...f, campaign_key: "", amount: "", sku: "" });
      onCreated();
    } catch (err) {
      if (err instanceof ApiError) {
        setFormError(err.message);
        setErrors(Object.fromEntries(err.fieldErrors.map((x) => [x.field, x.message])));
      } else setFormError("Erreur inattendue.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <details className="rounded-[--radius-card] border border-line bg-surface p-4">
      <summary className="cursor-pointer py-1 text-sm font-semibold">Saisir une dépense</summary>
      <form onSubmit={submit} noValidate className="mt-3 flex flex-col gap-3">
        {formError && <Alert variant="error">{formError}</Alert>}
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
          <Field label="Date" type="date" value={f.spend_date} error={errors.spend_date} onChange={(e) => setF({ ...f, spend_date: e.target.value })} />
          <Select label="Canal" value={f.channel} onChange={(e) => setF({ ...f, channel: e.target.value })}>
            {Object.entries(CHANNEL_LABEL).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </Select>
          <Field label="Campagne" value={f.campaign_key} error={errors.campaign_key} maxLength={200} onChange={(e) => setF({ ...f, campaign_key: e.target.value })} />
          <Field label="Montant (DH)" inputMode="decimal" value={f.amount} error={errors.amount} onChange={(e) => setF({ ...f, amount: e.target.value })} />
          <Field label="SKU (facultatif)" value={f.sku} error={errors.sku} hint="Vide = non alloué" maxLength={120} onChange={(e) => setF({ ...f, sku: e.target.value })} />
        </div>
        <div><Button type="submit" loading={busy}>Ajouter</Button></div>
      </form>
    </details>
  );
}
