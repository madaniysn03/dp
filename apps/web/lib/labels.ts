import type { OrderStatus } from "./types";

export const STATUS_LABEL: Record<OrderStatus, string> = {
  NEW: "Nouvelle",
  CONFIRMED: "Confirmée",
  SHIPPED: "Expédiée",
  DELIVERED: "Livrée",
  REFUSED: "Refusée",
  RETURNED: "Retournée",
  CANCELLED: "Annulée",
  UNKNOWN: "Inconnu",
};

export const STATUS_TONE: Record<OrderStatus, "positive" | "negative" | "warning" | "neutral" | "accent"> = {
  NEW: "neutral",
  CONFIRMED: "neutral",
  SHIPPED: "accent",
  DELIVERED: "positive",
  REFUSED: "negative",
  RETURNED: "negative",
  CANCELLED: "neutral",
  UNKNOWN: "warning",
};

export const REASON_LABEL: Record<string, string> = {
  INCOMPLETE_ORDERS: "Des commandes ont des données manquantes",
  AD_COVERAGE_UNCONFIRMED: "Dépenses publicitaires non confirmées pour la période",
  ZERO_OR_EMPTY_DENOMINATOR: "Pas de base de calcul sur la période",
  SEGMENT_WITHOUT_AD_ATTRIBUTION: "Non calculable sur un segment filtré",
  PRODUCT_FILTER_ACTIVE: "Filtre produit actif",
};

export const COST_LABEL: Record<string, string> = {
  product_cost: "Coût produit",
  outbound_fee: "Transport aller",
  return_fee: "Supplément retour / refus",
  packaging_fee: "Emballage",
  commission: "Commission",
  other_variable_cost: "Autres frais variables",
};

export const PROVENANCE_LABEL: Record<string, string> = {
  IMPORT: "Import",
  MANUAL: "Correction manuelle",
  DEFAULT: "Tarif par défaut",
  NOT_APPLICABLE: "Non applicable (statut)",
  UNKNOWN: "Inconnu",
  VALUE: "Import",
  ASSUMED_ZERO: "0 présumé (paramètre boutique)",
};

export function missingLabel(m: string): string {
  if (m === "refund_amount") return "Remboursement";
  if (m === "status") return "Statut";
  const line = /^lines\[(.+)\]\.(unit_cost|lost_quantity)$/.exec(m);
  if (line) return line[2] === "unit_cost" ? `Coût produit (ligne ${line[1]})` : `Quantité perdue (ligne ${line[1]})`;
  return COST_LABEL[m] ?? m;
}
