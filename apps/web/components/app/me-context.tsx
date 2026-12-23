"use client";

import { createContext, useContext } from "react";
import type { Me, Store } from "@/lib/types";

export type MeContextValue = {
  me: Me;
  /** Recharge le profil ; renvoie le profil frais, ou null en cas d'échec. */
  reload: () => Promise<Me | null>;
  /** Boutique affichée : la boutique réelle par défaut, ou l'espace de démonstration privé. */
  activeStore: Store | undefined;
  setActiveStoreId: (id: string) => void;
};

export const MeContext = createContext<MeContextValue | null>(null);

export function useMe() {
  const ctx = useContext(MeContext);
  if (!ctx) throw new Error("useMe doit être utilisé dans l'espace connecté");
  return ctx;
}
