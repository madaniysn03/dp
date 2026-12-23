import type { Metadata } from "next";
import { DemoProduct } from "@/features/demo/pages";

export const instant = false;
export const metadata: Metadata = { title: "Produit" };

export default function Page() {
  return <DemoProduct />;
}
