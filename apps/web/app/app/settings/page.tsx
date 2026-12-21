import type { Metadata } from "next";
import { Suspense } from "react";
import { LoadingBlock } from "@/components/ui/states";
import { SettingsPage } from "@/features/pages";

export const instant = false;
export const metadata: Metadata = { title: "Paramètres" };

export default function Page() {
  return (
    <Suspense fallback={<LoadingBlock />}>
      <SettingsPage />
    </Suspense>
  );
}
