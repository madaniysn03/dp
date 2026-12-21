import type { Metadata } from "next";
import { Suspense } from "react";
import { LoadingBlock } from "@/components/ui/states";
import { OverviewView } from "@/features/overview/overview-view";

export const instant = false;
export const metadata: Metadata = { title: "Vue d'ensemble" };

export default function OverviewPage() {
  return (
    <Suspense fallback={<LoadingBlock />}>
      <OverviewView />
    </Suspense>
  );
}
