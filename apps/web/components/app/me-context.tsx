"use client";

import { createContext, useContext } from "react";
import type { Me } from "@/lib/types";

export const MeContext = createContext<{ me: Me; reload: () => Promise<void> } | null>(null);

export function useMe() {
  const ctx = useContext(MeContext);
  if (!ctx) throw new Error("useMe doit être utilisé dans l'espace connecté");
  return ctx;
}
