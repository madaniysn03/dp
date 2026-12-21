import type { Metadata } from "next";
import { ImportsView } from "@/features/imports/imports-view";

export const instant = false;
export const metadata: Metadata = { title: "Imports" };

export default function ImportsPage() {
  return <ImportsView />;
}
