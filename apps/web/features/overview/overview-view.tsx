"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { useMe } from "@/components/app/me-context";
import { LoadingBlock } from "@/components/ui/states";
import { DashboardView } from "@/features/dashboard/dashboard-view";

export function OverviewView() {
  const { activeStore, reload } = useMe();
  const router = useRouter();
  useEffect(() => {
    if (activeStore) return;
    // Le profil en mémoire peut dater d'une visite précédente de la page (segments conservés par Next.js) :
    // on ne renvoie vers l'onboarding qu'après un profil rechargé confirmant l'absence de boutique.
    let cancelled = false;
    void reload().then((fresh) => {
      if (!cancelled && fresh && fresh.stores.length === 0) router.replace("/onboarding");
    });
    return () => {
      cancelled = true;
    };
  }, [activeStore, reload, router]);
  if (!activeStore) return <LoadingBlock rows={2} />;
  return <DashboardView key={activeStore.id} store={activeStore} />;
}
