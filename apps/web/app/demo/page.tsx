import type { Metadata } from "next";
import { DemoDashboard } from "@/features/demo/pages";

export const instant = false;
export const metadata: Metadata = { title: { absolute: "Vue d'ensemble · Démo fictive" } };

export default function Page() {
  return <DemoDashboard />;
}
