import type { Metadata } from "next";
import { DemoOrder } from "@/features/demo/pages";

export const instant = false;
export const metadata: Metadata = { title: "Commande" };

export default function Page() {
  return <DemoOrder />;
}
