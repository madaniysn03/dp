"use client";

import Link from "next/link";
import { useMe } from "@/components/app/me-context";
import { Alert } from "@/components/ui/alert";
import type { Store } from "@/lib/types";

export function useStore(): Store | undefined {
  return useMe().activeStore;
}

export function RequireStore({ children }: { children: (store: Store) => React.ReactNode }) {
  const store = useStore();
  if (!store) {
    return (
      <Alert variant="info" title="Aucune boutique pour l'instant">
        <Link href="/onboarding" className="font-medium text-accent hover:underline">Créer ma boutique ou ouvrir la démonstration</Link>
      </Alert>
    );
  }
  return <>{children(store)}</>;
}
