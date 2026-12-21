"""Outils communs aux planificateurs d'import : plans de groupe, corrections manuelles, caches."""

import uuid
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import select, tuple_
from sqlalchemy.orm import Session

from app.domain.imports.normalize import Group, RowIssue
from app.models import Carrier, ManualOverride, Product

CHUNK = 1000


@dataclass
class GroupPlan:
    key: str
    lines: list[int]
    action: str  # create | update | unchanged | rejected
    changes: dict[str, dict[str, Any]] = field(default_factory=dict)
    issues: list[RowIssue] = field(default_factory=list)
    apply: Callable[[], None] | None = None

    def error(self, code: str, field_name: str | None, message: str) -> None:
        self.issues.append(RowIssue(self.lines[0] if self.lines else None, self.key, code, field_name, message))
        self.action = "rejected"
        self.apply = None

    def warn(self, code: str, field_name: str | None, message: str) -> None:
        self.issues.append(RowIssue(self.lines[0] if self.lines else None, self.key, code, field_name, message,
                                    "WARNING"))


@dataclass
class PlanContext:
    db: Session
    store_id: uuid.UUID
    store_settings: dict
    batch_id: uuid.UUID | None
    actor_id: uuid.UUID | None
    replace_manual: bool = False
    now: datetime | None = None
    extra: dict[str, Any] = field(default_factory=dict)


def chunks(items: list, size: int = CHUNK) -> Iterable[list]:
    for i in range(0, len(items), size):
        yield items[i:i + size]


def jsonable(v: Any) -> Any:
    if isinstance(v, Decimal):
        return str(v)
    if isinstance(v, datetime):
        return v.isoformat()
    if isinstance(v, uuid.UUID):
        return str(v)
    return v


def to_decimal(v: Any) -> Decimal | None:
    return None if v is None else Decimal(str(v))


def to_dt(v: Any) -> datetime | None:
    return None if v is None else datetime.fromisoformat(v)


def same(a: Any, b: Any) -> bool:
    if isinstance(a, Decimal) or isinstance(b, Decimal):
        return to_decimal(a) == to_decimal(b)
    return a == b


class Overrides:
    """Champs corrigés manuellement : protégés contre l'écrasement silencieux."""

    def __init__(self, db: Session, store_id: uuid.UUID, entity_type: str, ids: list[uuid.UUID]) -> None:
        self.entity_type = entity_type
        self.fields: dict[uuid.UUID, set[str]] = {}
        self.db = db
        self.store_id = store_id
        for part in chunks(ids):
            for eid, f in db.execute(
                select(ManualOverride.entity_id, ManualOverride.field).where(
                    ManualOverride.store_id == store_id, ManualOverride.entity_type == entity_type,
                    ManualOverride.entity_id.in_(part))
            ):
                self.fields.setdefault(eid, set()).add(f)

    def protected(self, entity_id: uuid.UUID, field_name: str) -> bool:
        return field_name in self.fields.get(entity_id, set())

    def release(self, entity_id: uuid.UUID, field_name: str) -> None:
        """Remplacement explicite d'une correction manuelle : la protection est levée."""
        obj = self.db.execute(select(ManualOverride).where(
            ManualOverride.store_id == self.store_id, ManualOverride.entity_type == self.entity_type,
            ManualOverride.entity_id == entity_id, ManualOverride.field == field_name)).scalar_one_or_none()
        if obj is not None:
            self.db.delete(obj)


def check_override(plan: GroupPlan, ctx: PlanContext, ov: Overrides, entity_id: uuid.UUID, field_name: str,
                   old: Any, new: Any) -> bool:
    """True si la modification peut être appliquée."""
    if not ov.protected(entity_id, field_name):
        return True
    if ctx.replace_manual:
        plan.warn("MANUAL_OVERRIDE_REPLACED", field_name, "Correction manuelle remplacée par la valeur du fichier.")
        return True
    plan.issues.append(RowIssue(plan.lines[0], plan.key, "MANUAL_OVERRIDE_CONFLICT", field_name,
                                f"Valeur corrigée manuellement conservée ({jsonable(old)}) ; le fichier propose "
                                f"{jsonable(new)}. Choisissez « remplacer les corrections » pour l'écraser.",
                                "WARNING"))
    return False


class ProductCache:
    def __init__(self, ctx: PlanContext, skus: Iterable[str]) -> None:
        self.ctx = ctx
        self.by_sku: dict[str, Product] = {}
        wanted = sorted(set(skus))
        for part in chunks(wanted):
            for p in ctx.db.execute(select(Product).where(Product.store_id == ctx.store_id, Product.sku.in_(part))
                                    ).scalars():
                self.by_sku[p.sku] = p
        self.created = 0

    def existing(self, sku: str) -> Product | None:
        return self.by_sku.get(sku)

    def get_or_create(self, sku: str, name: str | None = None) -> Product:
        p = self.by_sku.get(sku)
        if p is None:
            p = Product(id=uuid.uuid4(), store_id=self.ctx.store_id, sku=sku, name=name, current_unit_cost=None,
                        active=True)
            self.ctx.db.add(p)
            self.by_sku[sku] = p
            self.created += 1
        return p


class CarrierCache:
    def __init__(self, ctx: PlanContext) -> None:
        self.ctx = ctx
        self.by_name = {c.name.casefold(): c for c in ctx.db.execute(
            select(Carrier).where(Carrier.store_id == ctx.store_id)).scalars()}
        self.created = 0

    def find(self, name: str) -> Carrier | None:
        return self.by_name.get(name.strip().casefold())

    def get_or_create(self, name: str) -> Carrier:
        c = self.find(name)
        if c is None:
            c = Carrier(id=uuid.uuid4(), store_id=self.ctx.store_id, name=name.strip()[:120])
            self.ctx.db.add(c)
            self.by_name[c.name.casefold()] = c
            self.created += 1
        return c


def load_orders_by_key(ctx: PlanContext, keys: list[tuple[str, str]]):  # type: ignore[no-untyped-def]
    from app.models import Order

    out = {}
    for part in chunks(sorted(set(keys))):
        rows = ctx.db.execute(select(Order).where(
            Order.store_id == ctx.store_id,
            tuple_(Order.source, Order.external_order_id).in_(part))).scalars()
        for o in rows:
            out[(o.source, o.external_order_id)] = o
    return out


def groups_of(groups: list[Group]) -> list[Group]:
    return sorted(groups, key=lambda g: g.key)
