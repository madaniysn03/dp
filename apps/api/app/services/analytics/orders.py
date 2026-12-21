"""Liste, détail et corrections manuelles des commandes."""

import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiError, not_found
from app.core.logging import request_id_var
from app.domain.period import Period
from app.domain.profitability.lines import allocate_order
from app.domain.profitability.order import compute_order, potential_amount, validate_order
from app.domain.profitability.summary import money_metric
from app.domain.profitability.types import COST_FIELDS, DomainValidationError, OrderResult
from app.models import AuditEvent, ManualOverride, Order, OrderCod, OrderCosts, OrderStatusEvent
from app.services.analytics.dashboard import compute_all
from app.services.analytics.loader import LoadedOrder, OrderFilters, load_orders
from app.services.analytics.serialize import out
from app.services.api_access import StoreAccessLike

SORTS = {
    "created_desc": (lambda x: x[0].row.created_at_source, True),
    "created_asc": (lambda x: x[0].row.created_at_source, False),
}


def _row(lo: LoadedOrder, r: OrderResult) -> dict[str, Any]:
    o = lo.row
    return {
        "id": str(o.id), "source": o.source, "external_order_id": o.external_order_id,
        "created_at": o.created_at_source.isoformat(), "status": o.status, "raw_status": o.raw_status,
        "carrier": lo.carrier, "tracking_id": o.tracking_id, "channel": o.channel, "campaign_key": o.campaign_key,
        "lines": len(lo.items), "units": sum(it.quantity for it, _ in lo.items),
        "potential_amount": out(r.potential_amount), "realized_net_revenue": out(r.realized_net_revenue),
        "direct_cost": out(r.direct_cost), "known_direct_cost": out(r.known_direct_cost),
        "contribution_before_ads": out(r.contribution_before_ads), "complete": r.complete,
        "missing": list(r.missing), "anomalies": list(r.anomalies),
    }


def list_orders(db: Session, access: StoreAccessLike, period: Period, filters: OrderFilters, *,
                incomplete_only: bool, sort: str, page: int, page_size: int) -> dict[str, Any]:
    loaded, results, invalid = compute_all(load_orders(db, access.store, period=period, filters=filters))
    pairs = list(zip(loaded, results, strict=True))
    if incomplete_only:
        pairs = [p for p in pairs if not p[1].complete]
    if sort in SORTS:
        key, rev = SORTS[sort]
        pairs.sort(key=key, reverse=rev)
    elif sort in ("contribution_asc", "contribution_desc"):
        known = [p for p in pairs if p[1].contribution_before_ads is not None]
        unknown = [p for p in pairs if p[1].contribution_before_ads is None]
        known.sort(key=lambda p: p[1].contribution_before_ads, reverse=sort == "contribution_desc")
        pairs = known + unknown  # inconnus toujours en fin de liste, jamais classés comme 0
    else:
        raise ApiError(422, "VALIDATION_ERROR", "Tri inconnu.")
    total = len(pairs)
    page_items = pairs[(page - 1) * page_size: page * page_size]
    return {
        "items": [_row(lo, r) for lo, r in page_items],
        "total": total, "page": page, "page_size": page_size, "invalid_orders": invalid,
        "totals": {
            "potential_amount": out(sum((r.potential_amount for _, r in pairs), Decimal("0"))),
            "realized_net_revenue": out(money_metric([r.realized_net_revenue for _, r in pairs])),
            "contribution_before_ads": out(money_metric([r.contribution_before_ads for _, r in pairs])),
            "incomplete": sum(1 for _, r in pairs if not r.complete),
        },
    }


def _load_one(db: Session, access: StoreAccessLike, order_id: uuid.UUID) -> LoadedOrder:
    found = load_orders(db, access.store, order_ids=[order_id])
    if not found:
        raise not_found("Commande introuvable.")
    return found[0]


def order_detail(db: Session, access: StoreAccessLike, order_id: uuid.UUID) -> dict[str, Any]:
    lo = _load_one(db, access, order_id)
    try:
        r = compute_order(lo.input)
    except DomainValidationError as e:
        raise ApiError(409, e.code, f"Données de commande incohérentes : {e}") from e
    allocs = {a.line_id: a for a in allocate_order(lo.input, r)}
    events = db.execute(select(OrderStatusEvent).where(OrderStatusEvent.store_id == access.store_id,
                                                       OrderStatusEvent.order_id == order_id)
                        .order_by(OrderStatusEvent.created_at)).scalars()
    cod = db.execute(select(OrderCod).where(OrderCod.store_id == access.store_id,
                                            OrderCod.order_id == order_id)).scalar_one_or_none()
    overrides = db.execute(select(ManualOverride).where(
        ManualOverride.store_id == access.store_id,
        ManualOverride.entity_id.in_([order_id, *[it.id for it, _ in lo.items]]))).scalars()
    defaults = ((lo.costs.provenance or {}).get("defaults", {}) if lo.costs else {})
    o = lo.row
    return {
        **_row(lo, r),
        "discount": out(o.discount), "shipping_charge": out(o.shipping_charge),
        "refund_amount": out(lo.input.refund_amount), "refund_provenance": lo.provenance.refund,
        "status_event_at": out(o.status_event_at), "shipped_at": out(o.shipped_at),
        "delivered_at": out(o.delivered_at), "returned_at": out(o.returned_at),
        "costs": {f: {"value": out(getattr(r.costs, f)), "provenance": lo.provenance.costs[f],
                      "default_snapshot": defaults.get(f)} for f in COST_FIELDS},
        "product_cost": out(r.costs.product_cost),
        "line_items": [{
            "id": str(it.id), "line_id": it.external_line_id, "product_id": str(p.id), "sku": p.sku,
            "name": p.name, "quantity": it.quantity, "unit_sale_price": out(it.unit_sale_price),
            "line_discount": out(it.line_discount), "unit_cost_snapshot": out(it.unit_cost_snapshot),
            "lost_quantity": it.lost_quantity,
            "realized_net_revenue": out(allocs[it.external_line_id].realized_net_revenue),
            "product_cost": out(allocs[it.external_line_id].product_cost),
            "contribution_before_ads": out(allocs[it.external_line_id].contribution_before_ads),
        } for it, p in sorted(lo.items, key=lambda x: x[0].external_line_id)],
        "status_events": [{"raw_status": e.raw_status, "status": e.normalized_status, "event_at": out(e.event_at),
                           "source": e.source, "note": e.note, "created_at": out(e.created_at)} for e in events],
        "cod": None if cod is None else {"collected_amount": out(cod.collected_amount),
                                         "withheld_fees": out(cod.withheld_fees),
                                         "other_withholdings": out(cod.other_withholdings)},
        "manual_overrides": [{"entity_type": m.entity_type, "field": m.field, "reason": m.reason,
                              "updated_at": out(m.updated_at)} for m in overrides],
    }


def _override(db: Session, access: StoreAccessLike, entity_type: str, entity_id: uuid.UUID, fld: str,
              value: Any, reason: str | None) -> None:
    m = db.execute(select(ManualOverride).where(
        ManualOverride.store_id == access.store_id, ManualOverride.entity_type == entity_type,
        ManualOverride.entity_id == entity_id, ManualOverride.field == fld)).scalar_one_or_none()
    if m is None:
        db.add(ManualOverride(id=uuid.uuid4(), store_id=access.store_id, entity_type=entity_type,
                              entity_id=entity_id, field=fld, value={"value": out(value)}, reason=reason,
                              actor_id=access.user.id))
    else:
        m.value, m.reason, m.actor_id = {"value": out(value)}, reason, access.user.id


def update_order(db: Session, access: StoreAccessLike, order_id: uuid.UUID, changes: dict[str, Any],
                 cost_changes: dict[str, Decimal | None], line_changes: dict[str, int | None],
                 reason: str | None) -> dict[str, Any]:
    """Corrections manuelles. Chaque champ modifié est protégé contre l'écrasement par un import."""
    lo = _load_one(db, access, order_id)
    o = lo.row
    db.execute(select(Order.id).where(Order.id == o.id).with_for_update())
    items = {it.external_line_id: it for it, _ in lo.items}
    unknown_lines = set(line_changes) - set(items)
    if unknown_lines:
        raise ApiError(422, "VALIDATION_ERROR", "Ligne de commande inconnue.")
    field_errors = []
    for lid, q in line_changes.items():
        if q is not None and not 0 <= q <= items[lid].quantity:
            field_errors.append({"field": f"lines.{lid}.lost_quantity",
                                 "message": f"Entre 0 et {items[lid].quantity}."})
    if "refund_amount" in changes and changes["refund_amount"] is not None:
        if changes["refund_amount"] > potential_amount(lo.input):
            field_errors.append({"field": "refund_amount",
                                 "message": "Le remboursement dépasse le montant dû par le client."})
    if field_errors:
        raise ApiError(422, "VALIDATION_ERROR", "Certaines valeurs sont invalides.", field_errors)

    audit: dict[str, Any] = {}
    if "refund_amount" in changes and changes["refund_amount"] != o.refund_amount:
        audit["refund_amount"] = {"from": out(o.refund_amount), "to": out(changes["refund_amount"])}
        o.refund_amount = changes["refund_amount"]
        _override(db, access, "order", o.id, "refund_amount", o.refund_amount, reason)
    if cost_changes:
        c = lo.costs
        if c is None:
            c = OrderCosts(order_id=o.id, store_id=access.store_id, provenance={})
            db.add(c)
        prov = dict(c.provenance or {})
        for f, v in cost_changes.items():
            if getattr(c, f) != v or (v is None and lo.provenance.costs[f] == "DEFAULT"):
                audit[f] = {"from": out(getattr(c, f)), "to": out(v)}
                setattr(c, f, v)
                prov[f] = {"kind": "MANUAL", "actor_id": str(access.user.id)}
                if v is None:
                    # « inconnu » explicite : le tarif par défaut figé ne s'applique plus à ce frais
                    prov["defaults"] = {k: x for k, x in prov.get("defaults", {}).items() if k != f}
                _override(db, access, "order_costs", o.id, f, v, reason)
        c.provenance = prov
    for lid, q in line_changes.items():
        it = items[lid]
        if it.lost_quantity != q:
            audit[f"lines.{lid}.lost_quantity"] = {"from": it.lost_quantity, "to": q}
            it.lost_quantity = q
            _override(db, access, "order_item", it.id, "lost_quantity", q, reason)
    if not audit:
        return order_detail(db, access, order_id)
    db.flush()
    # Contrôle final : la commande corrigée doit rester calculable par le moteur.
    try:
        fresh = _load_one(db, access, order_id)
        validate_order(fresh.input)
    except DomainValidationError as e:
        raise ApiError(422, e.code, str(e)) from e
    db.add(AuditEvent(store_id=access.store_id, actor_id=access.user.id, action="order.corrected",
                      entity_type="order", entity_id=o.id, changed_fields={"changes": audit, "reason": reason},
                      request_id=request_id_var.get()))
    db.flush()
    return order_detail(db, access, order_id)

