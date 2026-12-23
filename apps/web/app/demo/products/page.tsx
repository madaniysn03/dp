import type { Metadata } from "next";
import { DemoProducts } from "@/features/demo/pages";

export const instant = false;
export const metadata: Metadata = { title: "Produits" };

export default function Page() {
  return <DemoProducts />;
}
