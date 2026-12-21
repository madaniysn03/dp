"""Tableau de bord : agrégats de la cohorte, comparaison, série quotidienne, état des données."""

from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domain.enums import ImportState, ImportType
from app.domain.enums import OrderStatus as S
from app.domain.period import Period, iter_days
from app.domain.profitability.order import compute_order
from app.domain.profitability.simulator import break_even
from app.domain.profitability.summary import daily_series, summarize_products, summarize_store
from app.domain.profitability.types import DomainValidationError, OrderResult
from app.models import ImportBatch, Order, OrderItem, Store
from app.services.analytics.loader import LoadedOrder, OrderFilters, coverage_state, load_ads, load_orders
from app.services.analytics.serialize import out


def compute_all(loaded: list[LoadedOrder]) -> tuple[list[LoadedOrder], list[OrderResult], int]:
    ok, results, invalid = [], [], 0
    for lo in loaded:
        try:
            results.append(compute_order(lo.input))
            ok.append(lo)
        except DomainValidationError:
            invalid += 1  # donnée structurellement impossible : exclue et signalée, jamais interprétée
    return ok, results, invalid


def _summary(db: Session, store: Store, period: Period, filters: OrderFilters) -> dict[str, Any]:
    loaded, results, invalid = compute_all(load_orders(db, store, period=period, filters=filters))
    coverage, coverage_rows = coverage_state(db, store, period)
    ads = None if filters.is_segment else load_ads(db, store, period)
    summary = summarize_store([lo.input for lo in loaded], ads, coverage, results)
    return {"loaded": loaded, "results": results, "invalid": invalid, "ads": ads, "coverage": coverage,
            "coverage_rows": coverage_rows, "summary": summary}


def data_state(db: Session, store: Store) -> dict[str, Any]:
    last = {t.value: None for t in ImportType}
    for t, at in db.execute(select(ImportBatch.type, func.max(ImportBatch.completed_at)).where(
            ImportBatch.store_id == store.id, ImportBatch.state == ImportState.COMMITTED.value)
            .group_by(ImportBatch.type)):
        last[t] = at.isoformat() if at else None
    stale_days = int((store.settings or {}).get("stale_shipment_days", 10))
    cutoff = datetime.now(UTC) - timedelta(days=stale_days)
    stale = db.execute(select(func.count()).select_from(Order).where(
        Order.store_id == store.id, Order.status == S.SHIPPED.value,
        func.coalesce(Order.shipped_at, Order.status_event_at, Order.created_at_source) < cutoff)).scalar_one()
    missing_cost_lines = db.execute(select(func.count()).select_from(OrderItem).where(
        OrderItem.store_id == store.id, OrderItem.unit_cost_snapshot.is_(None))).scalar_one()
    total_orders = db.execute(select(func.count()).select_from(Order).where(Order.store_id == store.id)).scalar_one()
    return {"last_import": last, "stale_shipments": stale, "stale_shipment_days": stale_days,
            "lines_missing_cost": missing_cost_lines, "orders_total": total_orders}


def dashboard(db: Session, store: Store, period: Period, filters: OrderFilters, compare: bool) -> dict[str, Any]:
    cur = _summary(db, store, period, filters)
    s = cur["summary"]
    days = iter_days(period)
    series = daily_series([lo.input for lo in cur["loaded"]], cur["ads"] or [], days)
    products = summarize_products([lo.input for lo in cur["loaded"]], cur["ads"] or [], cur["coverage"]) \
        if not filters.is_segment else None
    ranked = []
    if products:
        known = [p for p in products.products if p.contribution_before_ads.known_subtotal is not None]
        known.sort(key=lambda p: p.contribution_before_ads.known_subtotal)
        ranked = [{"sku": p.sku, "orders": p.orders, "contribution_before_ads": out(p.contribution_before_ads),
                   "contribution_after_assigned_ads": out(p.contribution_after_assigned_ads),
                   "alerts": p.alerts} for p in known]
    result: dict[str, Any] = {
        "period": {"start": period.start.isoformat(), "end": period.end.isoformat(), "days": period.days},
        "segment": filters.is_segment,
        "summary": out(s),
        "invalid_orders": cur["invalid"],
        "ad_coverage": {"state": cur["coverage"].value, "confirmations": cur["coverage_rows"]},
        "break_even": out(break_even(s.realized_revenue, s.contribution_before_ads)),
        "series": out(series),
        "products_worst": ranked[:5],
        "products_best": list(reversed(ranked[-5:])) if ranked else [],
        "data_state": data_state(db, store),
    }
    if compare:
        prev = period.previous()
        p = _summary(db, store, prev, filters)["summary"]
        result["previous"] = {
            "period": {"start": prev.start.isoformat(), "end": prev.end.isoformat()},
            "summary": {k: out(getattr(p, k)) for k in (
                "orders_created", "realized_revenue", "contribution_before_ads", "contribution_after_ads",
                "ad_spend", "contribution_rate", "delivery_rate_closed", "refusal_rate_closed",
                "average_realized_basket", "revenue_to_ad_ratio", "direct_costs")},
        }
    return result
