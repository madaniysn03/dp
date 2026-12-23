import type { Metadata } from "next";
import { DemoCash } from "@/features/demo/pages";

export const instant = false;
export const metadata: Metadata = { title: "Trésorerie" };

export default function Page() {
  return <DemoCash />;
}
