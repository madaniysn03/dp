/** Types des réponses API. Les montants sont des chaînes décimales (ou null = inconnu). */
export type Money = string;

export type StoreSettings = {
  default_outbound_fee: Money | null;
  default_return_fee: Money | null;
  default_packaging_fee: Money | null;
  default_commission: Money | null;
  stale_shipment_days: number;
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
