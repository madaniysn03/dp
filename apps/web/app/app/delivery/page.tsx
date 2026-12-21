import type { Metadata } from "next";
import { Suspense } from "react";
import { LoadingBlock } from "@/components/ui/states";
import { DeliveryPage } from "@/features/pages";

export const instant = false;
export const metadata: Metadata = { title: "Livraison" };

export default function Page() {
  return (
    <Suspense fallback={<LoadingBlock />}>
      <DeliveryPage />
    </Suspense>
  );
}
