"use client";

import { useParams } from "next/navigation";
import { CashView } from "@/features/cash/cash-view";
import { DashboardView } from "@/features/dashboard/dashboard-view";
import { DeliveryView } from "@/features/delivery/delivery-view";
import { OrderDetailView } from "@/features/orders/order-detail-view";
import { OrdersView } from "@/features/orders/orders-view";
import { ProductDetailView } from "@/features/products/product-detail-view";
import { ProductsView } from "@/features/products/products-view";
import { useDemoStore } from "./demo-area";

export function DemoDashboard() {
  return <DashboardView store={useDemoStore()} />;
}
export function DemoOrders() {
  return <OrdersView store={useDemoStore()} />;
}
export function DemoOrder() {
  const { id } = useParams<{ id: string }>();
  return <OrderDetailView store={useDemoStore()} orderId={id} />;
}
export function DemoProducts() {
  return <ProductsView store={useDemoStore()} />;
}
export function DemoProduct() {
  const { id } = useParams<{ id: string }>();
  return <ProductDetailView store={useDemoStore()} productId={id} />;
}
export function DemoDelivery() {
  return <DeliveryView store={useDemoStore()} />;
}
export function DemoCash() {
  return <CashView store={useDemoStore()} />;
}
