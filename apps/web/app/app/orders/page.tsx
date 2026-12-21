import type { Metadata } from "next";
import { Suspense } from "react";
import { LoadingBlock } from "@/components/ui/states";
import { OrdersPage } from "@/features/pages";

export const instant = false;
export const metadata: Metadata = { title: "Commandes" };

export default function Page() {
  return (
    <Suspense fallback={<LoadingBlock />}>
      <OrdersPage />
    </Suspense>
  );
}
