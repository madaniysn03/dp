"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { useMe } from "@/components/app/me-context";
import { LoadingBlock } from "@/components/ui/states";
import { DashboardView } from "@/features/dashboard/dashboard-view";

export function OverviewView() {
  const { activeStore } = useMe();
  const router = useRouter();
  useEffect(() => {
    if (!activeStore) router.replace("/onboarding");
  }, [activeStore, router]);
  if (!activeStore) return <LoadingBlock rows={2} />;
  return <DashboardView key={activeStore.id} store={activeStore} />;
}
