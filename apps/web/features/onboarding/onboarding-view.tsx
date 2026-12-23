"use client";

import { ArrowRight, FlaskConical, Store as StoreIcon } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Brand } from "@/components/app/brand";
import { useMe } from "@/components/app/me-context";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { api, ApiError } from "@/lib/api";
import { parseMoneyInput } from "@/lib/money-input";
import type { Store } from "@/lib/types";

const FEES = [
  ["default_outbound_fee", "Transport aller (DH)"],
  ["default_return_fee", "Supplément retour / refus (DH)"],
  ["default_packaging_fee", "Emballage (DH)"],
  ["default_commission", "Commission fixe (DH)"],
  ["default_other_variable_cost", "Autres frais variables (DH)"],
] as const;

export function OnboardingView() {
  const { me, reload, setActiveStoreId } = useMe();
  const router = useRouter();
  const real = me.stores.find((s) => !s.is_demo);
  const demo = me.stores.find((s) => s.is_demo);
  const [demoBusy, setDemoBusy] = useState(false);
  const [demoError, setDemoError] = useState<string | null>(null);

  function open(s: Store) {
    setActiveStoreId(s.id);
    router.push("/app");
  }

  async function startDemo() {
    setDemoBusy(true);
    setDemoError(null);
    try {
      const res = await api<{ store: Store }>("/demo-store", { method: "POST" });
      await reload();
      open(res.store);
    } catch (e) {
      setDemoError(e instanceof ApiError ? e.message : "Erreur inattendue.");
      setDemoBusy(false);
    }
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-5xl flex-col gap-8 px-4 py-10">
      <Brand />
      <header>
        <h1 className="text-2xl font-semibold">Bienvenue{me.email ? `, ${me.email}` : ""}</h1>
        <p className="mt-1 text-ink-soft">Deux espaces séparés : une démonstration fictive pour découvrir l&apos;outil, et votre boutique réelle. Rien ne passe de l&apos;un à l&apos;autre.</p>
      </header>
      <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
        <Card className="flex flex-col gap-4 p-6">
          <div className="flex items-center gap-2"><FlaskConical className="size-5 text-accent" aria-hidden /><h2 className="text-lg font-semibold">Utiliser une boutique de démonstration</h2></div>
          <p className="text-sm text-ink-soft">Environ 350 commandes fictives sur 60 jours, avec coûts, livraisons, publicité et versements. Vous pouvez tout modifier puis remettre à zéro.</p>
          {demoError && <Alert variant="error">{demoError}</Alert>}
          <div className="mt-auto">
            {demo ? (
              <Button variant="secondary" onClick={() => open(demo)}>Ouvrir la démonstration <ArrowRight className="size-4" aria-hidden /></Button>
            ) : (
              <Button onClick={startDemo} loading={demoBusy}>Créer l&apos;espace de démonstration</Button>
            )}
          </div>
        </Card>
        <Card className="flex flex-col gap-4 p-6">
          <div className="flex items-center gap-2"><StoreIcon className="size-5 text-accent" aria-hidden /><h2 className="text-lg font-semibold">Importer mes données</h2></div>
          {real ? (
            <>
              <p className="text-sm text-ink-soft">Votre boutique <strong>{real.name}</strong> est créée. Suivez la liste de démarrage du tableau de bord.</p>
              <div className="mt-auto"><Button onClick={() => open(real)}>Aller au tableau de bord <ArrowRight className="size-4" aria-hidden /></Button></div>
            </>
          ) : (
            <CreateStoreForm onCreated={async (s) => { await reload(); open(s); }} />
          )}
        </Card>
      </div>
      <p className="text-xs text-ink-muted">
        Confidentialité : n&apos;importez pas de noms, téléphones ou adresses de clients — ces colonnes sont détectées et ignorées. Les fichiers bruts sont supprimés après l&apos;aperçu.{" "}
        <Link href="/app/settings" className="text-accent hover:underline">Paramètres et suppression</Link>
      </p>
    </main>
  );
}

function CreateStoreForm({ onCreated }: { onCreated: (s: Store) => Promise<void> }) {
  const [name, setName] = useState("");
  const [fees, setFees] = useState<Record<string, string>>({});
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const errs: Record<string, string> = {};
    const settings: Record<string, string | null> = {};
    if (!name.trim()) errs.name = "Le nom de la boutique est obligatoire.";
    for (const [k] of FEES) {
      const r = parseMoneyInput(fees[k] ?? "");
      if (!r.ok) errs[k] = r.error;
      else settings[k] = r.value;
    }
    setErrors(errs);
    if (Object.keys(errs).length) return;
    setBusy(true);
    setFormError(null);
    try {
      const s = await api<Store>("/stores", { method: "POST", body: { name: name.trim(), settings } });
      await onCreated(s);
    } catch (err) {
      if (err instanceof ApiError) {
        setFormError(err.message);
        setErrors(Object.fromEntries(err.fieldErrors.map((f) => [f.field.replace(/^settings\./, ""), f.message])));
      } else setFormError("Erreur inattendue.");
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-3">
      {formError && <Alert variant="error">{formError}</Alert>}
      <Field label="Nom de la boutique" value={name} error={errors.name} maxLength={120} onChange={(e) => setName(e.target.value)} />
      <p className="text-xs text-ink-muted">Devise : MAD · Fuseau : Africa/Casablanca.</p>
      <fieldset className="flex flex-col gap-2">
        <legend className="text-sm font-medium">Tarifs par défaut (facultatifs)</legend>
        <p className="text-xs text-ink-muted">Laissés vides, ces coûts restent « inconnus » tant qu&apos;un import ne les fournit pas — jamais comptés comme zéro.</p>
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
          {FEES.map(([k, label]) => (
            <Field key={k} label={label} inputMode="decimal" value={fees[k] ?? ""} error={errors[k]} onChange={(e) => setFees({ ...fees, [k]: e.target.value })} />
          ))}
        </div>
      </fieldset>
      <div><Button type="submit" loading={busy}>Créer ma boutique</Button></div>
    </form>
  );
}
