"""Figer les tarifs par défaut actuels sur les commandes existantes qui n'en ont pas (aperçu + confirmation).

Ne remplace jamais une valeur réelle (import, correction) ni un tarif déjà figé : seules les clés
absentes de `order_costs.provenance.defaults` sont complétées.
"""

import hashlib
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.core.logging import request_id_var
from app.models import AuditEvent, Order, OrderCosts
from app.services.api_access import StoreAccessLike
from app.services.imports.planners import _defaults_snapshot


def _plan(db: Session, access: StoreAccessLike) -> tuple[dict[str, str], list[tuple[uuid.UUID, OrderCosts | None, list[str]]]]:
    current = _defaults_snapshot(access.store.settings or {})
    if not current:
        return current, []
    costs = {c.order_id: c for c in db.execute(select(OrderCosts).where(
        OrderCosts.store_id == access.store_id)).scalars()}
    plan = []
    for (oid,) in db.execute(select(Order.id).where(Order.store_id == access.store_id).order_by(Order.id)):
        c = costs.get(oid)
        snap = ((c.provenance or {}).get("defaults", {}) if c else {})
        fields = [f for f in current if f not in snap and (c is None or getattr(c, f) is None)]
        if fields:
            plan.append((oid, c, fields))
    return current, plan


def _fingerprint(current: dict[str, str], plan: list) -> str:
    h = hashlib.sha256(repr(sorted(current.items())).encode())
    for oid, _, fields in plan:
        h.update(f"|{oid}:{','.join(fields)}".encode())
    return h.hexdigest()[:32]


def preview(db: Session, access: StoreAccessLike) -> dict[str, Any]:
    current, plan = _plan(db, access)
    by_field: dict[str, int] = {}
    for _, _, fields in plan:
        for f in fields:
            by_field[f] = by_field.get(f, 0) + 1
    return {"defaults": current, "orders": len(plan), "by_field": by_field, "fingerprint": _fingerprint(current, plan)}


def confirm(db: Session, access: StoreAccessLike, fingerprint: str) -> dict[str, Any]:
    current, plan = _plan(db, access)
    if _fingerprint(current, plan) != fingerprint:
        raise ApiError(409, "PREVIEW_STALE", "Les données ont changé depuis l'aperçu. Relancez l'aperçu.")
    now = datetime.now(UTC).isoformat()
    for oid, c, fields in plan:
        if c is None:
            c = OrderCosts(order_id=oid, store_id=access.store_id, provenance={})
            db.add(c)
        prov = dict(c.provenance or {})
        snap = dict(prov.get("defaults", {}))
        for f in fields:
            snap[f] = current[f]
        prov["defaults"] = snap
        prov.setdefault("defaults_at", now)
        c.provenance = prov
    db.add(AuditEvent(store_id=access.store_id, actor_id=access.user.id, action="store.defaults_applied",
                      entity_type="store", entity_id=access.store_id,
                      changed_fields={"defaults": current, "orders": len(plan)}, request_id=request_id_var.get()))
    db.flush()
    return {"orders": len(plan)}
