"use client";

import Link from "next/link";
import { useMe } from "@/components/app/me-context";
import { Alert } from "@/components/ui/alert";
import type { Store } from "@/lib/types";

export function useStore(): Store | undefined {
  const { me } = useMe();
  return me.stores.find((s) => !s.is_demo);
}

export function RequireStore({ children }: { children: (store: Store) => React.ReactNode }) {
  const store = useStore();
  if (!store) {
    return (
      <Alert variant="info" title="Créez d'abord votre boutique">
        <Link href="/app" className="font-medium text-accent hover:underline">Créer la boutique</Link>
      </Alert>
    );
  }
  return <>{children(store)}</>;
}
