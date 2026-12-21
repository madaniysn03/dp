"""Trésorerie COD : versements, allocations, rapprochement par commande. Jamais mélangée au résultat.

Un versement reçu ou alloué ne modifie aucune donnée de rentabilité (contribution inchangée).
"""

import uuid
from collections import defaultdict
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ApiError, not_found
from app.core.logging import request_id_var
from app.domain.enums import OrderStatus as S
from app.domain.money import ZERO, money
from app.domain.period import Period
from app.domain.profitability.order import potential_amount
from app.domain.reconciliation.cod import (
    AllocationError,
    CodInput,
    ReconciliationState,
    check_new_allocation,
    in_scope,
    reconcile_order,
    settlement_position,
)
from app.models import AuditEvent, Carrier, Order, OrderCod, Settlement, SettlementAllocation
from app.services.analytics.loader import load_orders
from app.services.analytics.serialize import out
from app.services.api_access import StoreAccessLike


def _allocated_by_order(db: Session, store_id: uuid.UUID, order_ids: list[uuid.UUID] | None = None) -> dict[uuid.UUID, Decimal]:
    q = select(SettlementAllocation.order_id, func.sum(SettlementAllocation.allocated_amount)).where(
        SettlementAllocation.store_id == store_id)
    if order_ids is not None:
        q = q.where(SettlementAllocation.order_id.in_(order_ids))
    return {oid: money(v) for oid, v in db.execute(q.group_by(SettlementAllocation.order_id))}


def _reconciliations(db: Session, access: StoreAccessLike, period: Period) -> list[dict[str, Any]]:
    loaded = load_orders(db, access.store, period=period)
    ids = [lo.row.id for lo in loaded]
    cods: dict[uuid.UUID, OrderCod] = {}
    for i in range(0, len(ids), 5000):
        for c in db.execute(select(OrderCod).where(OrderCod.store_id == access.store_id,
                                                   OrderCod.order_id.in_(ids[i:i + 5000]))).scalars():
            cods[c.order_id] = c
    alloc = _allocated_by_order(db, access.store_id, ids) if ids else {}
    rows = []
    for lo in loaded:
        c = cods.get(lo.row.id)
        ci = CodInput(status=S(lo.row.status), potential_amount=potential_amount(lo.input),
                      collected_amount=c.collected_amount if c else None, withheld_fees=c.withheld_fees if c else None,
                      other_withholdings=c.other_withholdings if c else None,
                      expected_override=c.expected_override if c else None)
        a = alloc.get(lo.row.id, ZERO)
        if not in_scope(ci, a):
            continue
        rec = reconcile_order(ci, a)
        rows.append({"id": str(lo.row.id), "external_order_id": lo.row.external_order_id, "source": lo.row.source,
                     "created_at": out(lo.row.created_at_source), "status": lo.row.status, "carrier": lo.carrier,
                     "expected": out(rec.expected.amount), "expected_basis": rec.expected.basis.value,
                     "collected_amount": out(ci.collected_amount), "withheld_fees": out(ci.withheld_fees),
                     "received": out(rec.received), "balance": out(rec.balance), "state": rec.state.value})
    return rows


def _settlement_rows(db: Session, access: StoreAccessLike, period: Period | None) -> list[dict[str, Any]]:
    q = select(Settlement, Carrier.name).join(Carrier, Carrier.id == Settlement.carrier_id).where(
        Settlement.store_id == access.store_id)
    if period:
        q = q.where(Settlement.received_at >= period.start, Settlement.received_at <= period.end)
    sets = list(db.execute(q.order_by(Settlement.received_at.desc())))
    allocs: dict[uuid.UUID, list[Decimal]] = defaultdict(list)
    counts: dict[uuid.UUID, int] = defaultdict(int)
    if sets:
        for sid, amt in db.execute(select(SettlementAllocation.settlement_id, SettlementAllocation.allocated_amount)
                                   .where(SettlementAllocation.store_id == access.store_id,
                                          SettlementAllocation.settlement_id.in_([s.id for s, _ in sets]))):
            allocs[sid].append(amt)
            counts[sid] += 1
    rows = []
    for s, carrier in sets:
        pos = settlement_position(s.received_amount, allocs[s.id])
        rows.append({"id": str(s.id), "carrier": carrier, "external_reference": s.external_reference,
                     "received_at": s.received_at.isoformat(), "received_amount": out(pos.received_amount),
                     "allocated": out(pos.allocated), "unallocated": out(pos.unallocated),
                     "allocations": counts[s.id], "note": s.note,
                     "origin": "IMPORT" if s.import_batch_id else "MANUAL"})
    return rows


def cash_overview(db: Session, access: StoreAccessLike, period: Period, state: str | None) -> dict[str, Any]:
    recs = _reconciliations(db, access, period)
    by_state = {s.value: 0 for s in ReconciliationState}
    expected_known = ZERO
    expected_unknown = 0
    estimated = 0
    received = ZERO
    balance_known = ZERO
    for r in recs:
        by_state[r["state"]] += 1
        received = money(received + Decimal(r["received"]))
        if r["expected"] is None:
            expected_unknown += 1
        else:
            expected_known = money(expected_known + Decimal(r["expected"]))
            balance_known = money(balance_known + Decimal(r["balance"]))
        if r["expected_basis"] == "ESTIMATED":
            estimated += 1
    settlements = _settlement_rows(db, access, period)
    all_unallocated = sum((Decimal(s["unallocated"]) for s in _settlement_rows(db, access, None)), ZERO)
    shown = [r for r in recs if state is None or r["state"] == state]
    return {
        "orders": {
            "count": len(recs), "by_state": by_state,
            "expected": {"value": out(expected_known) if expected_unknown == 0 else None,
                         "known_subtotal": out(expected_known), "unknown_orders": expected_unknown,
                         "estimated_orders": estimated},
            "received": out(received),
            "balance": {"value": out(balance_known) if expected_unknown == 0 else None,
                        "known_subtotal": out(balance_known)},
            "items": sorted(shown, key=lambda r: (r["state"] != "ECART", r["created_at"]))[:500],
            "items_total": len(shown),
        },
        "settlements": settlements,
        "settlements_total": out(money(sum((Decimal(s["received_amount"]) for s in settlements), ZERO))),
        "unallocated_all_time": out(money(all_unallocated)),
    }


def _carrier(db: Session, access: StoreAccessLike, name: str) -> Carrier:
    c = db.execute(select(Carrier).where(Carrier.store_id == access.store_id,
                                         func.lower(Carrier.name) == name.strip().lower())).scalar_one_or_none()
    if c is None:
        c = Carrier(id=uuid.uuid4(), store_id=access.store_id, name=name.strip())
        db.add(c)
        db.flush()
    return c


def create_settlement(db: Session, access: StoreAccessLike, carrier: str, reference: str, received_at: date,
                      amount: Decimal, note: str | None) -> dict[str, Any]:
    c = _carrier(db, access, carrier)
    s = Settlement(id=uuid.uuid4(), store_id=access.store_id, carrier_id=c.id, external_reference=reference.strip(),
                   received_at=received_at, received_amount=money(amount), note=note)
    db.add(s)
    try:
        db.flush()
    except IntegrityError as e:
        raise ApiError(409, "DUPLICATE", "Un versement avec cette référence existe déjà pour ce transporteur.") from e
    db.add(AuditEvent(store_id=access.store_id, actor_id=access.user.id, action="settlement.created",
                      entity_type="settlement", entity_id=s.id,
                      changed_fields={"amount": out(s.received_amount), "reference": s.external_reference},
                      request_id=request_id_var.get()))
    db.flush()
    return settlement_detail(db, access, s.id)


def settlement_detail(db: Session, access: StoreAccessLike, settlement_id: uuid.UUID) -> dict[str, Any]:
    row = db.execute(select(Settlement, Carrier.name).join(Carrier, Carrier.id == Settlement.carrier_id).where(
        Settlement.store_id == access.store_id, Settlement.id == settlement_id)).first()
    if row is None:
        raise not_found("Versement introuvable.")
    s, carrier = row
    allocs = list(db.execute(select(SettlementAllocation, Order.external_order_id, Order.source).join(
        Order, Order.id == SettlementAllocation.order_id).where(
        SettlementAllocation.store_id == access.store_id, SettlementAllocation.settlement_id == s.id)
        .order_by(SettlementAllocation.created_at)))
    pos = settlement_position(s.received_amount, [a.allocated_amount for a, _, _ in allocs])
    return {"id": str(s.id), "carrier": carrier, "external_reference": s.external_reference,
            "received_at": s.received_at.isoformat(), "received_amount": out(pos.received_amount),
            "allocated": out(pos.allocated), "unallocated": out(pos.unallocated), "note": s.note,
            "allocations": [{"id": str(a.id), "order_id": str(a.order_id), "external_order_id": ext, "source": src,
                             "amount": out(a.allocated_amount), "reference": a.allocation_reference,
                             "is_correction": a.is_correction, "note": a.note, "created_at": out(a.created_at),
                             "origin": "IMPORT" if a.import_batch_id else "MANUAL"} for a, ext, src in allocs]}


def add_allocation(db: Session, access: StoreAccessLike, settlement_id: uuid.UUID, order_ref: str,
                   amount: Decimal, is_correction: bool, note: str | None) -> dict[str, Any]:
    s = db.execute(select(Settlement).where(Settlement.store_id == access.store_id, Settlement.id == settlement_id)
                   .with_for_update()).scalar_one_or_none()
    if s is None:
        raise not_found("Versement introuvable.")
    ref = order_ref.strip()
    q = select(Order).where(Order.store_id == access.store_id)
    try:
        orders = list(db.execute(q.where(Order.id == uuid.UUID(ref))).scalars())
    except ValueError:
        orders = list(db.execute(q.where(Order.external_order_id == ref)).scalars())
    if not orders:
        raise ApiError(422, "UNMATCHED_ORDER", "Commande introuvable.", [{"field": "order", "message": "Commande introuvable."}])
    if len(orders) > 1:
        raise ApiError(422, "AMBIGUOUS_ORDER", "Plusieurs commandes portent cet identifiant (sources différentes).",
                       [{"field": "order", "message": "Identifiant ambigu."}])
    existing = [a for (a,) in db.execute(select(SettlementAllocation.allocated_amount).where(
        SettlementAllocation.settlement_id == s.id))]
    try:
        check_new_allocation(s.received_amount, existing, money(amount), is_correction=is_correction, note=note)
    except AllocationError as e:
        raise ApiError(422, e.code, str(e), [{"field": "amount", "message": str(e)}]) from e
    a = SettlementAllocation(id=uuid.uuid4(), store_id=access.store_id, settlement_id=s.id, order_id=orders[0].id,
                             allocation_reference=f"manual:{uuid.uuid4().hex[:12]}", allocated_amount=money(amount),
                             is_correction=is_correction, note=note, actor_id=access.user.id)
    db.add(a)
    db.add(AuditEvent(store_id=access.store_id, actor_id=access.user.id, action="settlement.allocated",
                      entity_type="settlement", entity_id=s.id,
                      changed_fields={"order_id": str(orders[0].id), "amount": out(a.allocated_amount),
                                      "is_correction": is_correction}, request_id=request_id_var.get()))
    db.flush()
    return settlement_detail(db, access, s.id)
