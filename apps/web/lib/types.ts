/** Types des réponses API. Les montants sont des chaînes décimales (ou null = inconnu). */
export type Money = string;

export type StoreSettings = {
  default_outbound_fee: Money | null;
  default_return_fee: Money | null;
  default_packaging_fee: Money | null;
  default_commission: Money | null;
  default_other_variable_cost: Money | null;
  stale_shipment_days: number;
  assume_no_refund_when_blank: boolean;
};

export type Store = {
  id: string;
  workspace_id: string;
  name: string;
  currency: "MAD";
  timezone: string;
  settings: StoreSettings;
  is_demo: boolean;
  created_at: string;
  role: string | null;
};

export type Me = {
  user_id: string;
  email: string | null;
  memberships: { workspace_id: string; role: string }[];
  stores: Store[];
};

/** Indicateur : value=null ⇒ résultat complet indisponible ; known_subtotal = provisoire partiel. */
export type Metric = { value: string | null; complete: boolean; known_subtotal: string | null; reason: string | null };

export type OrderStatus = "NEW" | "CONFIRMED" | "SHIPPED" | "DELIVERED" | "REFUSED" | "RETURNED" | "CANCELLED" | "UNKNOWN";
