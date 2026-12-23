"use client";

import { FlaskConical } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMe } from "@/components/app/me-context";

/** Choix de la boutique affichée (réelle / démonstration). Les deux espaces ne partagent aucune donnée. */
export function StoreSwitcher() {
  const { me, activeStore, setActiveStoreId } = useMe();
  const router = useRouter();
  if (!activeStore) return <span className="truncate text-sm font-medium">Aucune boutique</span>;
  if (me.stores.length < 2) return <span className="truncate text-sm font-medium">{activeStore.name}</span>;
  return (
    <label className="flex min-w-0 items-center gap-2 text-sm">
      <span className="sr-only">Boutique affichée</span>
      <select
        value={activeStore.id}
        onChange={(e) => {
          setActiveStoreId(e.target.value);
          router.push("/app");
        }}
        className="h-9 min-w-0 max-w-56 truncate rounded-lg border border-line-strong bg-surface px-2 font-medium"
      >
        {me.stores.map((s) => (
          <option key={s.id} value={s.id}>{s.is_demo ? `${s.name}` : s.name}</option>
        ))}
      </select>
    </label>
  );
}

/** Bandeau permanent tant que l'espace de démonstration est affiché. */
export function DemoBanner() {
  const { activeStore } = useMe();
  if (!activeStore?.is_demo) return null;
  return (
    <div role="note" className="flex flex-wrap items-center gap-x-3 gap-y-1 border-b border-warning/30 bg-warning-soft px-4 py-2 text-sm text-ink print:border-0 lg:px-6">
      <FlaskConical className="size-4 shrink-0 text-warning" aria-hidden />
      <span><strong>Espace de démonstration</strong> — données entièrement fictives, séparées de votre boutique réelle.</span>
      <Link href="/app/settings#demo" className="font-medium text-accent hover:underline">Remettre à zéro</Link>
    </div>
  );
}
