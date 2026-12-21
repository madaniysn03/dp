import type { Metadata } from "next";
import { OverviewView } from "@/features/overview/overview-view";

export const instant = false;
export const metadata: Metadata = { title: "Vue d'ensemble" };

export default function OverviewPage() {
  return <OverviewView />;
}
