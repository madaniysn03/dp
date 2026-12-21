import type { Metadata } from "next";
import { Suspense } from "react";
import { LoadingBlock } from "@/components/ui/states";
import { CashPage } from "@/features/pages";

export const instant = false;
export const metadata: Metadata = { title: "Trésorerie" };

export default function Page() {
  return (
    <Suspense fallback={<LoadingBlock />}>
      <CashPage />
    </Suspense>
  );
}
