"use client";

import { useState } from "react";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Select } from "@/components/ui/select";
import { api, ApiError } from "@/lib/api";

const VOLUMES = [
  ["<100", "Moins de 100 commandes / mois"],
  ["100-500", "100 à 500 commandes / mois"],
  ["500-2000", "500 à 2 000 commandes / mois"],
  [">2000", "Plus de 2 000 commandes / mois"],
] as const;

const EMPTY = { business_name: "", contact_name: "", contact_email: "", store_name: "", approximate_volume: "", message: "", website: "" };

export function LeadForm() {
  const [f, setF] = useState(EMPTY);
  const [consent, setConsent] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const errs: Record<string, string> = {};
    if (f.business_name.trim().length < 2) errs.business_name = "Nom de l'entreprise obligatoire.";
    if (f.contact_name.trim().length < 2) errs.contact_name = "Votre nom est obligatoire.";
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(f.contact_email.trim())) errs.contact_email = "Adresse email invalide.";
    if (!f.approximate_volume) errs.approximate_volume = "Choisissez un volume.";
    if (!consent) errs.consent = "Cochez la case pour envoyer la demande.";
    setErrors(errs);
    if (Object.keys(errs).length) return;
    setBusy(true);
    setFormError(null);
    try {
      const res = await api<{ message: string }>("/public/leads", {
        method: "POST",
        body: { ...f, store_name: f.store_name.trim() || null, message: f.message.trim() || null, website: f.website || null, consent },
      });
      setDone(res.message);
      setF(EMPTY);
      setConsent(false);
    } catch (err) {
      if (err instanceof ApiError) {
        setFormError(err.message);
        setErrors(Object.fromEntries(err.fieldErrors.map((x) => [x.field, x.message.replace(/^Value error, /, "")])));
      } else setFormError("Erreur inattendue.");
    } finally {
      setBusy(false);
    }
  }

  if (done) {
    return (
      <Alert variant="success" title="Demande enregistrée">
        {done} <button className="ml-1 font-medium text-accent hover:underline" onClick={() => setDone(null)}>Envoyer une autre demande</button>
      </Alert>
    );
  }
  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-4">
      {formError && <Alert variant="error">{formError}</Alert>}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Field label="Entreprise" value={f.business_name} error={errors.business_name} maxLength={160} autoComplete="organization" onChange={(e) => setF({ ...f, business_name: e.target.value })} />
        <Field label="Votre nom" value={f.contact_name} error={errors.contact_name} maxLength={120} autoComplete="name" onChange={(e) => setF({ ...f, contact_name: e.target.value })} />
        <Field label="Email professionnel" type="email" value={f.contact_email} error={errors.contact_email} maxLength={254} autoComplete="email" onChange={(e) => setF({ ...f, contact_email: e.target.value })} />
        <Field label="Nom de la boutique (facultatif)" value={f.store_name} error={errors.store_name} maxLength={160} onChange={(e) => setF({ ...f, store_name: e.target.value })} />
      </div>
      <Select label="Volume approximatif" value={f.approximate_volume} error={errors.approximate_volume} onChange={(e) => setF({ ...f, approximate_volume: e.target.value })}>
        <option value="">Choisir…</option>
        {VOLUMES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
      </Select>
      <label className="flex flex-col gap-1 text-sm font-medium">
        Commentaire (facultatif)
        <textarea value={f.message} maxLength={1000} rows={3} onChange={(e) => setF({ ...f, message: e.target.value })}
          className="rounded-lg border border-line-strong px-3 py-2 text-sm font-normal focus:outline-2 focus:outline-accent" />
      </label>
      {/* Champ piège anti-robot : invisible pour les personnes et les lecteurs d'écran */}
      <div aria-hidden className="absolute -left-[9999px] h-px w-px overflow-hidden">
        <label>Site web<input tabIndex={-1} autoComplete="off" value={f.website} onChange={(e) => setF({ ...f, website: e.target.value })} /></label>
      </div>
      <div>
        <label className="flex items-start gap-2 text-sm">
          <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} aria-invalid={Boolean(errors.consent)} aria-describedby={errors.consent ? "consent-error" : undefined} className="mt-1 accent-[--color-accent]" />
          <span>J&apos;accepte d&apos;être recontacté·e au sujet de l&apos;accès pilote. Ces informations servent uniquement à cette demande.</span>
        </label>
        {errors.consent && <p id="consent-error" className="mt-1 text-sm text-negative">{errors.consent}</p>}
      </div>
      <div><Button type="submit" loading={busy}>Envoyer la demande</Button></div>
      <p className="text-xs text-ink-muted">Aucun email automatique n&apos;est envoyé : votre demande est enregistrée et traitée par l&apos;équipe.</p>
    </form>
  );
}
