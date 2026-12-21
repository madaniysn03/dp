"use client";

import { useState } from "react";
import { useMe } from "@/components/app/me-context";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { api, ApiError } from "@/lib/api";
import { formatMoney } from "@/lib/format";
import { COST_LABEL } from "@/lib/labels";
import { moneyToInput, parseMoneyInput } from "@/lib/money-input";
import type { Store, StoreSettings } from "@/lib/types";

const FEES = [
  ["default_outbound_fee", "outbound_fee"],
  ["default_return_fee", "return_fee"],
  ["default_packaging_fee", "packaging_fee"],
  ["default_commission", "commission"],
  ["default_other_variable_cost", "other_variable_cost"],
] as const;

type DefaultsPreview = { defaults: Record<string, string>; orders: number; by_field: Record<string, number>; fingerprint: string };

export function SettingsView({ store }: { store: Store }) {
  const { reload } = useMe();
  const [name, setName] = useState(store.name);
  const [fees, setFees] = useState<Record<string, string>>(Object.fromEntries(FEES.map(([k]) => [k, moneyToInput(store.settings[k])])));
  const [staleDays, setStaleDays] = useState(String(store.settings.stale_shipment_days));
  const [assumeRefund, setAssumeRefund] = useState(store.settings.assume_no_refund_when_blank);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [status, setStatus] = useState<{ kind: "success" | "error"; text: string } | null>(null);
  const [saving, setSaving] = useState(false);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    const errs: Record<string, string> = {};
    const settings: Partial<StoreSettings> = {};
    for (const [k] of FEES) {
      const r = parseMoneyInput(fees[k]);
      if (!r.ok) errs[k] = r.error;
      else settings[k] = r.value;
    }
    const days = Number(staleDays);
    if (!/^\d+$/.test(staleDays) || days < 1 || days > 90) errs.stale = "Entre 1 et 90 jours.";
    if (!name.trim()) errs.name = "Le nom est obligatoire.";
    setErrors(errs);
    if (Object.keys(errs).length) return;
    setSaving(true);
    setStatus(null);
    try {
      await api(`/stores/${store.id}`, {
        method: "PATCH",
        body: { name: name.trim(), settings: { ...settings, stale_shipment_days: days, assume_no_refund_when_blank: assumeRefund } },
      });
      await reload();
      setStatus({ kind: "success", text: "Paramètres enregistrés. Ils s'appliquent aux nouvelles commandes." });
    } catch (err) {
      setStatus({ kind: "error", text: err instanceof ApiError ? err.message : "Erreur inattendue." });
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-6">
      <header>
        <h1 className="text-xl font-semibold">Paramètres</h1>
        <p className="mt-1 text-sm text-ink-muted">{store.currency} · {store.timezone}</p>
      </header>
      <Card className="p-6">
        <form onSubmit={save} noValidate className="flex flex-col gap-5">
          {status && <Alert variant={status.kind}>{status.text}</Alert>}
          <Field label="Nom de la boutique" value={name} onChange={(e) => setName(e.target.value)} error={errors.name} maxLength={120} />
          <fieldset>
            <legend className="text-sm font-semibold">Tarifs par défaut</legend>
            <p className="mt-1 text-xs text-ink-muted">
              Appliqués quand l&apos;import ne fournit pas le frais, et seulement si le statut permet qu&apos;il ait été engagé. Champ vide = inconnu (jamais 0). Ils sont figés sur chaque commande à sa création.
            </p>
            <div className="mt-3 grid grid-cols-1 gap-4 sm:grid-cols-2">
              {FEES.map(([k, c]) => (
                <Field key={k} label={`${COST_LABEL[c]} (DH)`} inputMode="decimal" placeholder="inconnu" value={fees[k]} error={errors[k]} onChange={(e) => setFees({ ...fees, [k]: e.target.value })} />
              ))}
            </div>
          </fieldset>
          <Field label="Expédition sans nouvelles après (jours)" inputMode="numeric" value={staleDays} error={errors.stale} onChange={(e) => setStaleDays(e.target.value)} hint="Déclenche l'alerte « expéditions sans nouvelles »." />
          <label className="flex items-start gap-2 text-sm">
            <input type="checkbox" checked={assumeRefund} onChange={(e) => setAssumeRefund(e.target.checked)} className="mt-1 accent-[--color-accent]" />
            <span>
              Considérer qu&apos;une commande <strong>livrée</strong> sans remboursement renseigné n&apos;a pas été remboursée
              <span className="block text-xs text-ink-muted">Désactivé par défaut : un remboursement inconnu rend le CA incomplet. Activé, la valeur est affichée « 0 présumé » sur chaque commande concernée.</span>
            </span>
          </label>
          <div><Button type="submit" loading={saving}>Enregistrer</Button></div>
        </form>
      </Card>
      <ApplyDefaultsCard store={store} />
    </div>
  );
}

function ApplyDefaultsCard({ store }: { store: Store }) {
  const [preview, setPreview] = useState<DefaultsPreview | null>(null);
  const [msg, setMsg] = useState<{ kind: "success" | "error"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  async function run<T>(fn: () => Promise<T>) {
    setBusy(true);
    setMsg(null);
    try {
      return await fn();
    } catch (err) {
      setMsg({ kind: "error", text: err instanceof ApiError ? err.message : "Erreur inattendue." });
    } finally {
      setBusy(false);
    }
  }
  return (
    <Card className="p-6">
      <h2 className="text-sm font-semibold">Commandes déjà importées</h2>
      <p className="mt-1 text-xs text-ink-muted">
        Figer les tarifs par défaut <em>enregistrés</em> sur les commandes qui n&apos;en ont pas encore. Les frais déjà connus et les tarifs déjà figés ne sont jamais remplacés.
      </p>
      {msg && <div className="mt-3"><Alert variant={msg.kind}>{msg.text}</Alert></div>}
      {!preview ? (
        <Button variant="secondary" className="mt-3" loading={busy} onClick={async () => { const p = await run(() => api<DefaultsPreview>(`/stores/${store.id}/apply-defaults/preview`, { method: "POST" })); if (p) setPreview(p); }}>
          Voir les commandes concernées
        </Button>
      ) : preview.orders === 0 ? (
        <p className="mt-3 text-sm">{Object.keys(preview.defaults).length === 0 ? "Aucun tarif par défaut enregistré." : "Aucune commande à compléter."} <button className="text-accent hover:underline" onClick={() => setPreview(null)}>Fermer</button></p>
      ) : (
        <div className="mt-3 rounded-lg border border-line bg-canvas p-4 text-sm">
          <p><strong>{preview.orders}</strong> commande(s) recevront des tarifs figés :</p>
          <ul className="mt-1 list-disc pl-5 text-ink-soft">
            {Object.entries(preview.by_field).map(([f, n]) => <li key={f}>{COST_LABEL[f]} : {n} commande(s), {formatMoney(preview.defaults[f])}</li>)}
          </ul>
          <div className="mt-3 flex gap-2">
            <Button loading={busy} onClick={async () => { const r = await run(() => api<{ orders: number }>(`/stores/${store.id}/apply-defaults/confirm`, { method: "POST", body: { fingerprint: preview.fingerprint } })); setPreview(null); if (r) setMsg({ kind: "success", text: `${r.orders} commande(s) complétée(s).` }); }}>Confirmer</Button>
            <Button variant="secondary" onClick={() => setPreview(null)}>Annuler</Button>
          </div>
        </div>
      )}
    </Card>
  );
}
