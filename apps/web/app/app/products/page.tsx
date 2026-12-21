import type { Metadata } from "next";
import { Suspense } from "react";
import { LoadingBlock } from "@/components/ui/states";
import { ProductsPage } from "@/features/pages";

export const instant = false;
export const metadata: Metadata = { title: "Produits" };

export default function Page() {
  return (
    <Suspense fallback={<LoadingBlock />}>
      <ProductsPage />
    </Suspense>
  );
}
