import type { Metadata } from "next";
import { Suspense } from "react";
import { LoadingBlock } from "@/components/ui/states";
import { ReportPage } from "@/features/pages";

export const instant = false;
export const metadata: Metadata = { title: "Rapport" };

export default function Page() {
  return (
    <Suspense fallback={<LoadingBlock />}>
      <ReportPage />
    </Suspense>
  );
}
