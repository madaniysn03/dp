"use client";

import { useState } from "react";
import { useMe } from "@/components/app/me-context";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { api, ApiError } from "@/lib/api";
import { DashboardView } from "@/features/dashboard/dashboard-view";

export function OverviewView() {
  const { me, reload } = useMe();
  const store = me.stores.find((s) => !s.is_demo);
  const [name, setName] = useState("");
  const [fieldError, setFieldError] = useState<string>();
  const [formError, setFormError] = useState<string>();
  const [saving, setSaving] = useState(false);

  async function createStore(e: React.FormEvent) {
    e.preventDefault();
    if (!name.trim()) {
      setFieldError("Le nom de la boutique est obligatoire.");
      return;
    }
    setSaving(true);
    setFieldError(undefined);
    setFormError(undefined);
    try {
      await api("/stores", { method: "POST", body: { name: name.trim() } });
      await reload();
    } catch (err) {
      if (err instanceof ApiError && err.fieldErrors.length) setFieldError(err.fieldErrors[0].message);
      else setFormError(err instanceof ApiError ? err.message : "Erreur inattendue.");
    } finally {
      setSaving(false);
    }
  }

  if (!store) {
    return (
      <div className="mx-auto max-w-lg">
        <h1 className="text-xl font-semibold">Créer votre boutique</h1>
        <p className="mt-1 text-sm text-ink-muted">Devise MAD, fuseau Africa/Casablanca. Vous pourrez modifier ces réglages plus tard.</p>
        <Card className="mt-6 p-6">
          <form onSubmit={createStore} className="flex flex-col gap-4" noValidate>
            {formError && <Alert variant="error">{formError}</Alert>}
            <Field label="Nom de la boutique" value={name} onChange={(e) => setName(e.target.value)} error={fieldError} maxLength={120} required />
            <Button type="submit" loading={saving} className="self-start">
              Créer la boutique
            </Button>
          </form>
        </Card>
      </div>
    );
  }

  return <DashboardView store={store} />;
}
