"use client";

import { RequireStore } from "@/components/app/require-store";
import { AdsView } from "./ads/ads-view";
import { CashView } from "./cash/cash-view";
import { DashboardView } from "./dashboard/dashboard-view";
import { DeliveryView } from "./delivery/delivery-view";
import { ReportView } from "./report/report-view";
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
export function AdsPage() {
  return <RequireStore>{(s) => <AdsView store={s} />}</RequireStore>;
}
export function DeliveryPage() {
  return <RequireStore>{(s) => <DeliveryView store={s} />}</RequireStore>;
}
export function CashPage() {
  return <RequireStore>{(s) => <CashView store={s} />}</RequireStore>;
}
export function ReportPage() {
  return <RequireStore>{(s) => <ReportView store={s} />}</RequireStore>;
}
export { DashboardView };
