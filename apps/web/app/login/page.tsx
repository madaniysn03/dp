"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Brand } from "@/components/app/brand";
import { useAuth } from "@/components/app/auth-provider";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { getAuthClient } from "@/lib/auth";

export default function LoginPage() {
  const router = useRouter();
  const { session, loading } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [errors, setErrors] = useState<{ email?: string; password?: string; form?: string }>({});
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (!loading && session) router.replace("/app");
  }, [loading, session, router]);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    const next: typeof errors = {};
    if (!/^\S+@\S+\.\S+$/.test(email)) next.email = "Saisissez une adresse email valide.";
    if (!password) next.password = "Saisissez votre mot de passe.";
    setErrors(next);
    if (Object.keys(next).length) return;

    setSubmitting(true);
    const { error } = await getAuthClient().signInWithPassword({ email: email.trim(), password });
    setSubmitting(false);
    if (error) {
      setErrors({
        form:
          error.status === 400
            ? "Email ou mot de passe incorrect."
            : error.status === 429
              ? "Trop de tentatives. Patientez quelques minutes."
              : "Connexion impossible pour le moment. Réessayez.",
      });
      return;
    }
    router.replace("/app");
  }

  return (
    <main className="flex min-h-screen items-center justify-center px-4 py-12">
      <div className="w-full max-w-sm">
        <div className="mb-8 flex justify-center">
          <Brand />
        </div>
        <Card className="p-6">
          <h1 className="text-lg font-semibold">Connexion à votre espace pilote</h1>
          <p className="mt-1 text-sm text-ink-muted">Les comptes pilotes sont créés sur invitation.</p>
          <form className="mt-6 flex flex-col gap-4" onSubmit={onSubmit} noValidate>
            {errors.form && <Alert variant="error">{errors.form}</Alert>}
            <Field
              label="Email professionnel"
              type="email"
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              error={errors.email}
              required
            />
            <Field
              label="Mot de passe"
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              error={errors.password}
              required
            />
            <Button type="submit" loading={submitting} className="mt-2 w-full">
              Se connecter
            </Button>
          </form>
        </Card>
        <p className="mt-6 text-center text-xs text-ink-muted">
          Mot de passe oublié ? Contactez l&apos;équipe qui vous a ouvert l&apos;accès pilote.
        </p>
      </div>
    </main>
  );
}
