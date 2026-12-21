import type { Metadata } from "next";
import { Suspense } from "react";
import { LoadingBlock } from "@/components/ui/states";
import { AdsPage } from "@/features/pages";

export const instant = false;
export const metadata: Metadata = { title: "Publicité" };

export default function Page() {
  return (
    <Suspense fallback={<LoadingBlock />}>
      <AdsPage />
    </Suspense>
  );
}
