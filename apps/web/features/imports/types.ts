export type ImportType = "ORDERS" | "PRODUCTS" | "DELIVERY" | "AD_SPEND" | "SETTLEMENTS" | "SETTLEMENT_ALLOCATIONS";

export type FieldSpec = { name: string; label: string; kind: string; required: boolean; help: string | null };

export type Analysis = {
  headers: string[];
  personal_columns: string[];
  row_count: number;
  encoding: string;
  delimiter: string;
  suggested_mapping: Record<string, string>;
  samples: Record<string, string[]>;
  fields: FieldSpec[];
};

export type Issue = {
  line: number | null;
  group: string | null;
  code: string;
  field: string | null;
  message: string;
  severity: "ERROR" | "WARNING";
};

export type Summary = {
  rows_total: number;
  groups_total: number;
  groups_valid: number;
  groups_rejected: number;
  create: number;
  update: number;
  unchanged: number;
  errors: number;
  warnings: number;
  conflicts: number;
  issues_by_code: Record<string, number>;
  unknown_statuses: Record<string, number>;
  previously_imported_at: string | null;
  products_created?: number;
  carriers_created?: number;
  coverage_invalidated?: [string, string][];
  applied?: number;
  no_change?: boolean;
};

export type Preview = {
  batch_id: string;
  state: string;
  expires_at: string | null;
  summary: Summary;
  issues: Issue[];
  examples: { group: string; action: string; lines: number[]; changes: Record<string, { from?: unknown; to?: unknown }> }[];
};

export type Batch = {
  id: string;
  type: ImportType;
  source: string;
  state: "PREVIEWED" | "COMMITTED" | "EXPIRED" | "CANCELLED" | "FAILED" | "DRAFT" | "COMMITTING";
  row_count: number | null;
  summary: Summary;
  created_at: string;
  completed_at: string | null;
};

export const IMPORT_TYPES: { value: ImportType; label: string; description: string }[] = [
  { value: "ORDERS", label: "Commandes", description: "Export de votre boutique, une ligne par article." },
  { value: "PRODUCTS", label: "Coûts produits", description: "SKU et coût unitaire d'achat." },
  { value: "DELIVERY", label: "Livraison", description: "Export transporteur : statuts, frais, montants collectés." },
  { value: "AD_SPEND", label: "Dépenses publicitaires", description: "Dépenses journalières par canal et campagne." },
  { value: "SETTLEMENTS", label: "Versements", description: "Virements reçus des transporteurs." },
  { value: "SETTLEMENT_ALLOCATIONS", label: "Allocations de versements", description: "Répartition d'un versement par commande." },
];

export const TYPE_LABEL: Record<ImportType, string> = Object.fromEntries(
  IMPORT_TYPES.map((t) => [t.value, t.label]),
) as Record<ImportType, string>;

export const STATUS_OPTIONS = [
  ["NEW", "Nouvelle"],
  ["CONFIRMED", "Confirmée"],
  ["SHIPPED", "Expédiée"],
  ["DELIVERED", "Livrée"],
  ["REFUSED", "Refusée (non livrée)"],
  ["RETURNED", "Retournée après livraison"],
  ["CANCELLED", "Annulée"],
] as const;

export const ISSUE_LABEL: Record<string, string> = {
  MISSING_REQUIRED: "Champ obligatoire manquant",
  INVALID_DATE: "Date invalide",
  INVALID_MONEY: "Montant invalide",
  INVALID_QUANTITY: "Quantité invalide",
  INVALID_CURRENCY: "Devise non MAD",
  INVALID_CHANNEL: "Canal inconnu",
  INVALID_BOOLEAN: "Valeur oui/non invalide",
  UNKNOWN_STATUS: "Statut non reconnu",
  DUPLICATE_CONFLICT: "Doublon contradictoire",
  DUPLICATE_ROW: "Ligne en double",
  UNMATCHED_ORDER: "Commande introuvable",
  UNMATCHED_SETTLEMENT: "Versement introuvable",
  AMBIGUOUS_TRACKING: "N° de suivi ambigu",
  STALE_EVENT: "Événement plus ancien",
  STATUS_CONFLICT: "Statut incompatible",
  MANUAL_OVERRIDE_CONFLICT: "Correction manuelle protégée",
  MANUAL_OVERRIDE_REPLACED: "Correction manuelle remplacée",
  PARTIAL_FULFILLMENT_UNSUPPORTED: "Livraison/retour partiel non pris en charge",
  PII_IN_IDENTIFIER: "Donnée personnelle dans un identifiant",
  GROUP_REJECTED: "Entité rejetée",
  AGGREGATE_DETAIL_OVERLAP: "Total et détail mélangés",
  ALLOCATION_EXCEEDS_SETTLEMENT: "Allocation supérieure au versement",
  UNKNOWN_SKU: "SKU inconnu",
  LINE_ID_MISMATCH: "Identifiants de ligne différents",
  LINES_NOT_IN_FILE: "Lignes absentes du fichier",
  COST_NOT_RETROACTIVE: "Coût non rétroactif",
  AD_COVERAGE_INVALIDATED: "Confirmation publicitaire à refaire",
  RECOVERY_IGNORED: "Récupération ignorée",
  INVALID_IDENTIFIER: "Identifiant invalide",
  INVALID_ALLOCATION: "Allocation invalide",
};
