import type { Metadata } from "next";
import { DemoOrders } from "@/features/demo/pages";

export const instant = false;
export const metadata: Metadata = { title: "Commandes" };

export default function Page() {
  return <DemoOrders />;
}
