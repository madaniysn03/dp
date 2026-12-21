import type { Metadata } from "next";
import { Suspense } from "react";
import { LoadingBlock } from "@/components/ui/states";
import { ProductDetailPage } from "@/features/pages";

export const instant = false;
export const metadata: Metadata = { title: "Produit" };

export default async function Page({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return (
    <Suspense fallback={<LoadingBlock />}>
      <ProductDetailPage id={id} />
    </Suspense>
  );
}
