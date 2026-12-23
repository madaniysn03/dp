import type { Metadata } from "next";
import { Suspense } from "react";
import { LoadingBlock } from "@/components/ui/states";
import { DemoArea } from "@/features/demo/demo-area";

export const instant = false;
export const metadata: Metadata = { title: { template: "%s · Démo fictive", default: "Démo fictive" }, robots: { index: false } };

export default function DemoLayout({ children }: LayoutProps<"/demo">) {
  return (
    <Suspense fallback={<LoadingBlock />}>
      <DemoArea>{children}</DemoArea>
    </Suspense>
  );
}
