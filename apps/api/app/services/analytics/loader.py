"""Adaptateur base → moteur pur : charge une cohorte de commandes et résout les valeurs par défaut.

Règles de résolution (docs/business-rules.md §4 et §9) :
- une valeur présente sur la commande (import transporteur ou correction manuelle) prime toujours ;
- sinon, le tarif par défaut de la boutique **figé à la création de la commande**
  (`order_costs.provenance.defaults`) s'applique seulement si le statut permet que le frais ait été
  engagé (statut inconnu exclu : rien n'est présumé) ;
- sinon le moteur décide : 0 « non applicable par statut » ou INCONNU ;
- remboursement vide d'une commande LIVRÉE : 0 uniquement si la boutique a activé explicitement
  `assume_no_refund_when_blank` ; la valeur est alors marquée « présumée ».
"""

import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.domain.enums import OrderStatus as S
from app.domain.period import Period, local_day
from app.domain.profitability.order import APPLICABLE
from app.domain.profitability.types import (
    COST_FIELDS,
    AdCoverageState,
    AdSpendItem,
    LineInput,
    OrderCostsInput,
    OrderInput,
)
from app.models import (
    AdCoverage,
    AdSpend,
    Carrier,
    ManualOverride,
    Order,
    OrderCosts,
    OrderItem,
    Product,
    Store,
)

CHUNK = 5000


@dataclass
class Provenance:
    """Origine de chaque valeur résolue (affichée dans le détail commande)."""

    costs: dict[str, str] = field(default_factory=dict)  # IMPORT | MANUAL | DEFAULT | NOT_APPLICABLE | UNKNOWN
    refund: str = "VALUE"  # VALUE | MANUAL | ASSUMED_ZERO | UNKNOWN | NOT_APPLICABLE


@dataclass
class LoadedOrder:
    row: Order
    items: list[tuple[OrderItem, Product]]
    costs: OrderCosts | None
    carrier: str | None
    input: OrderInput
    provenance: Provenance


@dataclass(frozen=True)
class OrderFilters:
    statuses: tuple[str, ...] = ()
    carrier_ids: tuple[uuid.UUID, ...] = ()
    product_id: uuid.UUID | None = None
    search: str | None = None  # identifiant commande ou n° de suivi (préfixe)

    @property
    def is_segment(self) -> bool:
        """Filtre qui exclut des commandes : pas d'attribution publicitaire possible."""
        return bool(self.statuses or self.carrier_ids or self.search)


def settings_flag(store: Store, name: str) -> bool:
    return bool((store.settings or {}).get(name))


def _cost_value(status: S, fld: str, costs: OrderCosts | None, manual: set[str]) -> tuple[Decimal | None, str]:
    value = getattr(costs, fld) if costs is not None else None
    if value is not None:
        return value, "MANUAL" if fld in manual else "IMPORT"
    defaults = (costs.provenance or {}).get("defaults", {}) if costs is not None else {}
    if fld in defaults and status in APPLICABLE[fld] and status != S.UNKNOWN:
        return Decimal(defaults[fld]), "DEFAULT"
    return None, ("UNKNOWN" if status in APPLICABLE[fld] else "NOT_APPLICABLE")


def build_input(store: Store, o: Order, items: list[tuple[OrderItem, Product]], costs: OrderCosts | None,
                carrier: str | None, manual: dict[str, set[str]]) -> tuple[OrderInput, Provenance]:
    status = S(o.status)
    prov = Provenance()
    resolved: dict[str, Decimal | None] = {}
    for f in COST_FIELDS:
        resolved[f], prov.costs[f] = _cost_value(status, f, costs, manual.get("order_costs", set()))
    refund = o.refund_amount
    if refund is not None:
        prov.refund = "MANUAL" if "refund_amount" in manual.get("order", set()) else "VALUE"
    elif status not in (S.DELIVERED, S.RETURNED):
        prov.refund = "NOT_APPLICABLE"
    elif status == S.DELIVERED and settings_flag(store, "assume_no_refund_when_blank"):
        refund, prov.refund = Decimal("0"), "ASSUMED_ZERO"
    else:
        prov.refund = "UNKNOWN"
    lines = tuple(
        LineInput(line_id=it.external_line_id, sku=p.sku, quantity=it.quantity, unit_sale_price=it.unit_sale_price,
                  line_discount=it.line_discount, unit_cost_snapshot=it.unit_cost_snapshot,
                  lost_quantity=it.lost_quantity)
        for it, p in sorted(items, key=lambda x: x[0].external_line_id)
    )
    return OrderInput(
        order_id=str(o.id), status=status, lines=lines, discount=o.discount, shipping_charge=o.shipping_charge,
        refund_amount=refund, costs=OrderCostsInput(**resolved), carrier=carrier, campaign_key=o.campaign_key,
        created_day=local_day(o.created_at_source, store.timezone),
    ), prov


def _manual_fields(db: Session, store_id: uuid.UUID, order_ids: list[uuid.UUID],
                   item_ids: list[uuid.UUID]) -> dict[uuid.UUID, dict[str, set[str]]]:
    out: dict[uuid.UUID, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    ids = list(order_ids) + list(item_ids)
    if not ids:
        return out
    for i in range(0, len(ids), CHUNK):
        for et, eid, f in db.execute(select(ManualOverride.entity_type, ManualOverride.entity_id, ManualOverride.field)
                                     .where(ManualOverride.store_id == store_id,
                                            ManualOverride.entity_id.in_(ids[i:i + CHUNK]))):
            out[eid][et].add(f)
    return out


def load_orders(db: Session, store: Store, *, period: Period | None = None, filters: OrderFilters = OrderFilters(),
                order_ids: list[uuid.UUID] | None = None) -> list[LoadedOrder]:
    q = select(Order).where(Order.store_id == store.id)
    if period is not None:
        start, end = period.utc_bounds(store.timezone)
        q = q.where(Order.created_at_source >= start, Order.created_at_source < end)
    if order_ids is not None:
        q = q.where(Order.id.in_(order_ids))
    if filters.statuses:
        q = q.where(Order.status.in_(filters.statuses))
    if filters.carrier_ids:
        q = q.where(Order.carrier_id.in_(filters.carrier_ids))
    if filters.search:
        term = filters.search.strip()
        q = q.where(or_(Order.external_order_id.ilike(f"{_escape(term)}%", escape="\\"),
                        Order.tracking_id.ilike(f"{_escape(term)}%", escape="\\")))
    if filters.product_id:
        q = q.where(Order.id.in_(select(OrderItem.order_id).where(OrderItem.store_id == store.id,
                                                                   OrderItem.product_id == filters.product_id)))
    orders = list(db.execute(q).scalars())
    if not orders:
        return []
    ids = [o.id for o in orders]
    items: dict[uuid.UUID, list[tuple[OrderItem, Product]]] = defaultdict(list)
    costs: dict[uuid.UUID, OrderCosts] = {}
    for i in range(0, len(ids), CHUNK):
        part = ids[i:i + CHUNK]
        for it, p in db.execute(select(OrderItem, Product).join(
                Product, and_(Product.id == OrderItem.product_id, Product.store_id == OrderItem.store_id))
                .where(OrderItem.store_id == store.id, OrderItem.order_id.in_(part))):
            items[it.order_id].append((it, p))
        for c in db.execute(select(OrderCosts).where(OrderCosts.store_id == store.id,
                                                     OrderCosts.order_id.in_(part))).scalars():
            costs[c.order_id] = c
    carriers = {c.id: c.name for c in db.execute(select(Carrier).where(Carrier.store_id == store.id)).scalars()}
    manual = _manual_fields(db, store.id, ids, [it.id for v in items.values() for it, _ in v])
    out = []
    for o in orders:
        if not items.get(o.id):
            continue  # impossible via l'import (commande sans ligne) ; ignorée plutôt qu'interprétée
        carrier = carriers.get(o.carrier_id) if o.carrier_id else None
        inp, prov = build_input(store, o, items[o.id], costs.get(o.id), carrier, manual.get(o.id, {}))
        out.append(LoadedOrder(o, items[o.id], costs.get(o.id), carrier, inp, prov))
    return out


def _escape(s: str) -> str:
    return s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def load_ads(db: Session, store: Store, period: Period) -> list[AdSpendItem]:
    rows = db.execute(select(AdSpend, Product.sku).outerjoin(
        Product, and_(Product.id == AdSpend.product_id, Product.store_id == AdSpend.store_id))
        .where(AdSpend.store_id == store.id, AdSpend.spend_date >= period.start, AdSpend.spend_date <= period.end))
    return [AdSpendItem(spend_date=a.spend_date, amount=a.amount, sku=sku, channel=a.channel,
                        campaign_key=a.campaign_key) for a, sku in rows]


def coverage_state(db: Session, store: Store, period: Period) -> tuple[AdCoverageState, list[dict[str, Any]]]:
    """Confirmé seulement si chaque jour de la période est couvert par une confirmation valide."""
    rows = list(db.execute(select(AdCoverage).where(
        AdCoverage.store_id == store.id, AdCoverage.invalidated_at.is_(None),
        AdCoverage.start_date <= period.end, AdCoverage.end_date >= period.start)).scalars())
    days: dict[date, set[str]] = {}
    for r in rows:
        d = max(r.start_date, period.start)
        while d <= min(r.end_date, period.end):
            days.setdefault(d, set()).add(r.coverage_status)
            d = date.fromordinal(d.toordinal() + 1)
    meta = [{"id": str(r.id), "start": r.start_date.isoformat(), "end": r.end_date.isoformat(), "status": r.coverage_status,
             "confirmed_at": r.confirmed_at.isoformat()} for r in rows]
    if len(days) < period.days:
        return AdCoverageState.UNCONFIRMED, meta
    statuses = set().union(*days.values())
    if statuses == {"CONFIRMED_NONE"}:
        return AdCoverageState.CONFIRMED_NONE, meta
    return AdCoverageState.CONFIRMED_COMPLETE, meta
