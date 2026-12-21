"use client";

import { RequireStore } from "@/components/app/require-store";
import { DashboardView } from "./dashboard/dashboard-view";
import { OrderDetailView } from "./orders/order-detail-view";
import { OrdersView } from "./orders/orders-view";
import { ProductDetailView } from "./products/product-detail-view";
import { ProductsView } from "./products/products-view";
import { SettingsView } from "./settings/settings-view";

/** Points d'entrée client des pages privées (la boutique est requise). */
export function OrdersPage() {
  return <RequireStore>{(s) => <OrdersView store={s} />}</RequireStore>;
}
export function OrderDetailPage({ id }: { id: string }) {
  return <RequireStore>{(s) => <OrderDetailView store={s} orderId={id} />}</RequireStore>;
}
export function ProductsPage() {
  return <RequireStore>{(s) => <ProductsView store={s} />}</RequireStore>;
}
export function ProductDetailPage({ id }: { id: string }) {
  return <RequireStore>{(s) => <ProductDetailView store={s} productId={id} />}</RequireStore>;
}
export function SettingsPage() {
  return <RequireStore>{(s) => <SettingsView key={s.id} store={s} />}</RequireStore>;
}
export { DashboardView };
