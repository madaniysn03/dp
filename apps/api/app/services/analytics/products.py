"""Produits : rentabilité par SKU, détail, coût courant et application rétroactive avec aperçu."""

import dataclasses
import hashlib
import uuid
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from app.core.errors import ApiError, not_found
from app.core.logging import request_id_var
from app.domain.money import money, sum_known
from app.domain.period import Period
from app.domain.profitability.order import compute_order
from app.domain.profitability.summary import summarize_products
from app.models import AuditEvent, ManualOverride, Order, OrderItem, Product
from app.services.analytics.dashboard import compute_all
from app.services.analytics.loader import OrderFilters, coverage_state, load_ads, load_orders
from app.services.analytics.orders import _override
from app.services.analytics.serialize import out
from app.services.api_access import StoreAccessLike


def _product_out(p: Product) -> dict[str, Any]:
    return {"id": str(p.id), "sku": p.sku, "name": p.name, "variant": p.variant,
            "current_unit_cost": out(p.current_unit_cost), "active": p.active}


def _missing_cost_lines(db: Session, store_id: uuid.UUID) -> dict[uuid.UUID, int]:
    rows = db.execute(select(OrderItem.product_id, OrderItem.id).where(
        OrderItem.store_id == store_id, OrderItem.unit_cost_snapshot.is_(None)))
    counts: dict[uuid.UUID, int] = {}
    for pid, _ in rows:
        counts[pid] = counts.get(pid, 0) + 1
    return counts


def list_products(db: Session, access: StoreAccessLike, period: Period) -> dict[str, Any]:
    store = access.store
    loaded, _, invalid = compute_all(load_orders(db, store, period=period))
    coverage, _ = coverage_state(db, store, period)
    breakdown = summarize_products([lo.input for lo in loaded], load_ads(db, store, period), coverage)
    by_sku = {p.sku: p for p in breakdown.products}
    catalog = list(db.execute(select(Product).where(Product.store_id == store.id).order_by(Product.sku)).scalars())
    missing = _missing_cost_lines(db, store.id)
    items = []
    for p in catalog:
        s = by_sku.get(p.sku)
        items.append({**_product_out(p), "lines_missing_cost": missing.get(p.id, 0),
                      "summary": out(s) if s else None})
    return {"items": items, "unallocated_ad_spend": out(breakdown.unallocated_ad_spend),
            "reconciled_store_contribution": out(breakdown.reconciled_store_contribution),
            "ad_coverage": coverage.value, "invalid_orders": invalid}


def _get(db: Session, access: StoreAccessLike, product_id: uuid.UUID) -> Product:
    p = db.execute(select(Product).where(Product.store_id == access.store_id, Product.id == product_id)) \
        .scalar_one_or_none()
    if p is None:
        raise not_found("Produit introuvable.")
    return p


def product_detail(db: Session, access: StoreAccessLike, product_id: uuid.UUID, period: Period) -> dict[str, Any]:
    p = _get(db, access, product_id)
    store = access.store
    loaded, results, _ = compute_all(load_orders(db, store, period=period,
                                                 filters=OrderFilters(product_id=product_id)))
    coverage, _ = coverage_state(db, store, period)
    ads = [a for a in load_ads(db, store, period) if a.sku == p.sku]
    breakdown = summarize_products([lo.input for lo in loaded], ads, coverage, sku_filter={p.sku})
    s = breakdown.products[0] if breakdown.products else None
    snapshots: dict[str, int] = {}
    for (snap,) in db.execute(select(OrderItem.unit_cost_snapshot).where(
            OrderItem.store_id == store.id, OrderItem.product_id == p.id)):
        k = "inconnu" if snap is None else str(snap)
        snapshots[k] = snapshots.get(k, 0) + 1
    orders = []
    for lo, r in sorted(zip(loaded, results, strict=True), key=lambda x: x[0].row.created_at_source, reverse=True)[:50]:
        orders.append({"id": str(lo.row.id), "external_order_id": lo.row.external_order_id,
                       "created_at": out(lo.row.created_at_source), "status": lo.row.status,
                       "quantity": sum(it.quantity for it, pr in lo.items if pr.id == p.id),
                       "contribution_before_ads": out(r.contribution_before_ads), "complete": r.complete})
    return {**_product_out(p), "summary": out(s) if s else None,
            "cost_snapshots": [{"unit_cost": k, "lines": v} for k, v in sorted(snapshots.items())],
            "orders": orders, "ad_coverage": coverage.value}


def update_product(db: Session, access: StoreAccessLike, product_id: uuid.UUID, changes: dict[str, Any],
                   reason: str | None) -> dict[str, Any]:
    """Le coût courant ne s'applique qu'aux nouvelles commandes ; voir apply-cost pour l'historique."""
    p = _get(db, access, product_id)
    audit = {}
    if changes.get("current_unit_cost") is not None:
        changes["current_unit_cost"] = money(changes["current_unit_cost"])
    for f, v in changes.items():
        if getattr(p, f) != v:
            audit[f] = {"from": out(getattr(p, f)), "to": out(v)}
            setattr(p, f, v)
            _override(db, access, "product", p.id, f, v, reason)
    if audit:
        db.add(AuditEvent(store_id=access.store_id, actor_id=access.user.id, action="product.updated",
                          entity_type="product", entity_id=p.id, changed_fields=audit,
                          request_id=request_id_var.get()))
        db.flush()
    return _product_out(p)


# ── Application rétroactive d'un coût (aperçu puis confirmation) ────────────────


def _targets(db: Session, access: StoreAccessLike, p: Product, unit_cost: Decimal, scope: str,
             start: date | None, end: date | None) -> list[OrderItem]:
    q = select(OrderItem).join(Order, and_(Order.id == OrderItem.order_id, Order.store_id == OrderItem.store_id)) \
        .where(OrderItem.store_id == access.store_id, OrderItem.product_id == p.id)
    if scope == "MISSING_ONLY":
        q = q.where(OrderItem.unit_cost_snapshot.is_(None))
    else:
        q = q.where((OrderItem.unit_cost_snapshot.is_(None)) | (OrderItem.unit_cost_snapshot != unit_cost))
    if start and end:
        a, b = Period(start, end).utc_bounds(access.store.timezone)
        q = q.where(Order.created_at_source >= a, Order.created_at_source < b)
    items = list(db.execute(q.order_by(OrderItem.id)).scalars())
    protected = {eid for (eid,) in db.execute(select(ManualOverride.entity_id).where(
        ManualOverride.store_id == access.store_id, ManualOverride.entity_type == "order_item",
        ManualOverride.field == "unit_cost_snapshot", ManualOverride.entity_id.in_([i.id for i in items])))} \
        if items else set()
    return [i for i in items if i.id not in protected]


def _fingerprint(items: list[OrderItem], unit_cost: Decimal) -> str:
    h = hashlib.sha256(str(unit_cost).encode())
    for i in items:
        h.update(f"|{i.id}:{i.unit_cost_snapshot}".encode())
    return h.hexdigest()[:32]


def apply_cost_preview(db: Session, access: StoreAccessLike, product_id: uuid.UUID, unit_cost: Decimal,
                       scope: str, start: date | None, end: date | None) -> dict[str, Any]:
    p = _get(db, access, product_id)
    items = _targets(db, access, p, unit_cost, scope, start, end)
    order_ids = sorted({i.order_id for i in items})
    before, after = [], []
    target_ids = {i.id for i in items}
    for lo in load_orders(db, access.store, order_ids=order_ids):
        try:
            before.append(compute_order(lo.input).contribution_before_ads)
            new_lines = tuple(dataclasses.replace(l, unit_cost_snapshot=unit_cost)
                              if any(it.id in target_ids and it.external_line_id == l.line_id for it, _ in lo.items)
                              else l for l in lo.input.lines)
            after.append(compute_order(dataclasses.replace(lo.input, lines=new_lines)).contribution_before_ads)
        except Exception:  # noqa: BLE001 — commande incohérente : exclue de l'estimation
            continue
    b_known, b_unknown = sum_known(before)
    a_known, a_unknown = sum_known(after)
    return {
        "product_id": str(p.id), "unit_cost": out(money(unit_cost)), "scope": scope,
        "lines": len(items), "orders": len(order_ids),
        "lines_with_previous_cost": sum(1 for i in items if i.unit_cost_snapshot is not None),
        "contribution_before": {"known": out(b_known), "unknown_orders": b_unknown},
        "contribution_after": {"known": out(a_known), "unknown_orders": a_unknown},
        "orders_becoming_complete": b_unknown - a_unknown,
        "delta_on_known": out(money(a_known - b_known)) if a_unknown == 0 and b_unknown == 0 else None,
        "fingerprint": _fingerprint(items, money(unit_cost)),
    }


def apply_cost_confirm(db: Session, access: StoreAccessLike, product_id: uuid.UUID, unit_cost: Decimal,
                       scope: str, start: date | None, end: date | None, fingerprint: str) -> dict[str, Any]:
    p = _get(db, access, product_id)
    db.execute(select(Product.id).where(Product.id == p.id).with_for_update())
    items = _targets(db, access, p, unit_cost, scope, start, end)
    if _fingerprint(items, money(unit_cost)) != fingerprint:
        raise ApiError(409, "PREVIEW_STALE", "Les données ont changé depuis l'aperçu. Relancez l'aperçu.")
    for i in items:
        i.unit_cost_snapshot = money(unit_cost)
    db.add(AuditEvent(store_id=access.store_id, actor_id=access.user.id, action="product.cost_applied",
                      entity_type="product", entity_id=p.id,
                      changed_fields={"unit_cost": out(money(unit_cost)), "scope": scope, "lines": len(items),
                                      "start": out(start), "end": out(end)},
                      request_id=request_id_var.get()))
    db.flush()
    return {"applied_lines": len(items), "orders": len({i.order_id for i in items})}


