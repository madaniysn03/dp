import type { Metadata } from "next";
import { DemoDelivery } from "@/features/demo/pages";

export const instant = false;
export const metadata: Metadata = { title: "Livraison" };

export default function Page() {
  return <DemoDelivery />;
}
