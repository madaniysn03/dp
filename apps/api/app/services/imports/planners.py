"""Planification (aperçu) et application (validation) des imports, par type.

Chaque planificateur compare les groupes normalisés à l'état courant de la base et produit,
pour chaque groupe, une action (create / update / unchanged / rejected), le détail des
changements et une fonction d'application. L'aperçu n'applique rien ; la validation
re-planifie sur l'état courant puis applique dans une seule transaction.

Règles d'idempotence (CDC §7.3) :
- clés métier uniques ; réimporter le même fichier ne change rien ;
- une colonne absente ou une cellule vide ne modifie jamais une valeur existante ;
- un import partiel ne supprime rien ;
- un statut plus ancien n'écrase pas un statut plus récent ; non comparable ⇒ conflit signalé ;
- une correction manuelle n'est jamais écrasée sans choix explicite.
"""

import uuid
from collections import defaultdict
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select

from app.domain.enums import StatusSource
from app.domain.enums import OrderStatus as S
from app.domain.imports.normalize import Group
from app.domain.imports.statuses import StatusDecision, decide_status
from app.domain.money import money
from app.models import (
    AdCoverage,
    AdSpend,
    Order,
    OrderCod,
    OrderCosts,
    OrderItem,
    OrderStatusEvent,
    Product,
    Settlement,
    SettlementAllocation,
)
from app.services.imports.common import (
    CarrierCache,
    GroupPlan,
    Overrides,
    PlanContext,
    ProductCache,
    check_override,
    chunks,
    groups_of,
    jsonable,
    load_orders_by_key,
    same,
    to_decimal,
    to_dt,
)

DEFAULT_FIELDS = {
    "outbound_fee": "default_outbound_fee",
    "return_fee": "default_return_fee",
    "packaging_fee": "default_packaging_fee",
    "commission": "default_commission",
    "other_variable_cost": "default_other_variable_cost",
}


def _defaults_snapshot(settings: dict) -> dict[str, str]:
    """Tarifs par défaut figés à la création de la commande (jamais modifiés rétroactivement)."""
    return {f: settings[k] for f, k in DEFAULT_FIELDS.items() if settings.get(k) is not None}


def _now(ctx: PlanContext) -> datetime:
    return ctx.now or datetime.now(UTC)


# ── Commandes ───────────────────────────────────────────────────────────────────

ORDER_SCALARS = {  # champ payload → (attribut modèle, convertisseur)
    "created_at": ("created_at_source", to_dt),
    "order_discount": ("discount", to_decimal),
    "shipping_charge": ("shipping_charge", to_decimal),
    "refund_amount": ("refund_amount", to_decimal),
    "channel": ("channel", lambda v: v),
    "campaign_key": ("campaign_key", lambda v: v),
    "tracking_id": ("tracking_id", lambda v: v),
}
LINE_SCALARS = {
    "quantity": ("quantity", int),
    "unit_sale_price": ("unit_sale_price", to_decimal),
    "line_discount": ("line_discount", to_decimal),
    "lost_quantity": ("lost_quantity", int),
}


def plan_orders(ctx: PlanContext, groups: list[Group]) -> list[GroupPlan]:
    db = ctx.db
    existing = load_orders_by_key(ctx, [(g.payload["source"], g.payload["order_id"]) for g in groups])
    order_ids = [o.id for o in existing.values()]
    items_by_order: dict[uuid.UUID, dict[str, OrderItem]] = defaultdict(dict)
    for part in chunks(order_ids):
        for it in db.execute(select(OrderItem).where(OrderItem.store_id == ctx.store_id,
                                                     OrderItem.order_id.in_(part))).scalars():
            items_by_order[it.order_id][it.external_line_id] = it
    products = ProductCache(ctx, [l["sku"] for g in groups for l in g.payload["lines"]])
    product_by_id = {p.id: p for p in products.by_sku.values()}
    missing_ids = {it.product_id for d in items_by_order.values() for it in d.values()} - set(product_by_id)
    for part in chunks(sorted(missing_ids)):
        for p in db.execute(select(Product).where(Product.store_id == ctx.store_id, Product.id.in_(part))).scalars():
            product_by_id[p.id] = p
    carriers = CarrierCache(ctx)
    ov_orders = Overrides(db, ctx.store_id, "order", order_ids)
    ov_items = Overrides(db, ctx.store_id, "order_item",
                         [it.id for d in items_by_order.values() for it in d.values()])
    defaults = _defaults_snapshot(ctx.store_settings)
    plans: list[GroupPlan] = []
    ctx.extra["products"] = products
    ctx.extra["carriers"] = carriers

    for g in groups_of(groups):
        p = g.payload
        plan = GroupPlan(g.key, g.lines, "unchanged")
        current = existing.get((p["source"], p["order_id"]))
        incoming_status = S(p["status"])
        status_at = to_dt(p.get("status_event_at"))

        if current is None:
            plan.action = "create"
            plan.changes = {"status": {"to": p["status"]}, "lines": {"to": len(p["lines"])}}

            def _create(p=p, incoming_status=incoming_status, status_at=status_at) -> None:
                order = Order(
                    id=uuid.uuid4(), store_id=ctx.store_id, source=p["source"], external_order_id=p["order_id"],
                    created_at_source=to_dt(p["created_at"]), status=incoming_status.value,
                    raw_status=p.get("raw_status"), status_event_at=status_at,
                    discount=to_decimal(p.get("order_discount")) or Decimal("0"),
                    shipping_charge=to_decimal(p.get("shipping_charge")) or Decimal("0"),
                    refund_amount=to_decimal(p.get("refund_amount")),
                    carrier_id=carriers.get_or_create(p["carrier"]).id if p.get("carrier") else None,
                    tracking_id=p.get("tracking_id"), channel=p.get("channel"), campaign_key=p.get("campaign_key"),
                    last_import_batch_id=ctx.batch_id,
                )
                db.add(order)
                for l in p["lines"]:
                    prod = products.get_or_create(l["sku"], l.get("product_name"))
                    db.add(OrderItem(
                        id=uuid.uuid4(), store_id=ctx.store_id, order_id=order.id, external_line_id=l["line_id"],
                        product_id=prod.id, quantity=l["quantity"], unit_sale_price=to_decimal(l["unit_sale_price"]),
                        line_discount=to_decimal(l.get("line_discount")) or Decimal("0"),
                        # Snapshot du coût courant au moment de l'import ; inconnu si le produit n'a pas de coût.
                        unit_cost_snapshot=prod.current_unit_cost, lost_quantity=l.get("lost_quantity"),
                    ))
                db.add(OrderCosts(order_id=order.id, store_id=ctx.store_id,
                                  provenance={"defaults": defaults, "defaults_at": _now(ctx).isoformat()}
                                  if defaults else {}))
                db.add(OrderStatusEvent(
                    id=uuid.uuid4(), store_id=ctx.store_id, order_id=order.id, raw_status=p.get("raw_status"),
                    normalized_status=incoming_status.value, event_at=status_at, source=StatusSource.IMPORT.value,
                    import_batch_id=ctx.batch_id, actor_id=ctx.actor_id))

            plan.apply = _create
            plans.append(plan)
            continue

        # Commande existante : mise à jour des seuls champs fournis.
        updates: dict[str, Any] = {}
        for fld, (attr, conv) in ORDER_SCALARS.items():
            if fld not in p:
                continue
            new, old = conv(p[fld]), getattr(current, attr)
            if not same(old, new) and check_override(plan, ctx, ov_orders, current.id, attr, old, new):
                updates[attr] = new
                plan.changes[attr] = {"from": jsonable(old), "to": jsonable(new)}
        if p.get("carrier"):
            c = carriers.find(p["carrier"])
            if c is None or c.id != current.carrier_id:
                updates["carrier_name"] = p["carrier"]
                plan.changes["carrier"] = {"to": p["carrier"]}

        status_change = None
        decision = decide_status(S(current.status), current.status_event_at, incoming_status, status_at)
        if decision == StatusDecision.APPLY:
            if check_override(plan, ctx, ov_orders, current.id, "status", current.status, incoming_status.value):
                status_change = incoming_status
                plan.changes["status"] = {"from": current.status, "to": incoming_status.value}
        elif decision == StatusDecision.STALE:
            plan.warn("STALE_EVENT", "raw_status", "Statut plus ancien que l'état connu : ignoré.")
        elif decision == StatusDecision.CONFLICT:
            plan.warn("STATUS_CONFLICT", "raw_status",
                      f"Statut {incoming_status.value} incompatible avec l'état connu {current.status} sans date "
                      "comparable : non appliqué. Corrigez manuellement si nécessaire.")

        cur_items = items_by_order.get(current.id, {})
        native_existing = any(not k.startswith("sku:") for k in cur_items)
        native_incoming = any(not l["line_id"].startswith("sku:") for l in p["lines"])
        if cur_items and native_existing != native_incoming:
            plan.error("LINE_ID_MISMATCH", "order_line_id",
                       "Les identifiants de ligne du fichier ne correspondent pas à ceux déjà importés "
                       "(ID natif vs SKU). Utilisez le même mapping que l'import initial.")
            plans.append(plan)
            continue
        line_updates: list[tuple[OrderItem, dict[str, Any]]] = []
        new_lines: list[dict] = []
        for l in p["lines"]:
            it = cur_items.get(l["line_id"])
            if it is None:
                new_lines.append(l)
                plan.changes.setdefault("lines_added", {"to": 0})["to"] += 1
                continue
            prod = product_by_id.get(it.product_id)
            if prod is not None and prod.sku != l["sku"]:
                plan.error("DUPLICATE_CONFLICT", "sku",
                           f"La ligne {l['line_id']} est déjà associée au SKU {prod.sku}, pas à {l['sku']}.")
                break
            lu: dict[str, Any] = {}
            for fld, (attr, conv) in LINE_SCALARS.items():
                if fld not in l:
                    continue
                new, old = conv(l[fld]), getattr(it, attr)
                if not same(old, new) and check_override(plan, ctx, ov_items, it.id, attr, old, new):
                    lu[attr] = new
                    plan.changes[f"lines[{l['line_id']}].{attr}"] = {"from": jsonable(old), "to": jsonable(new)}
            if lu:
                line_updates.append((it, lu))
        if plan.action == "rejected":
            plans.append(plan)
            continue
        if any(lid not in {l["line_id"] for l in p["lines"]} for lid in cur_items):
            plan.warn("LINES_NOT_IN_FILE", None, "Des lignes déjà connues sont absentes du fichier : conservées.")

        if updates or status_change or line_updates or new_lines:
            plan.action = "update"

            def _update(current=current, updates=updates, status_change=status_change, status_at=status_at, p=p,
                        line_updates=line_updates, new_lines=new_lines) -> None:
                for attr, val in updates.items():
                    if attr == "carrier_name":
                        current.carrier_id = carriers.get_or_create(val).id
                    else:
                        if ov_orders.protected(current.id, attr):
                            ov_orders.release(current.id, attr)
                        setattr(current, attr, val)
                if status_change is not None:
                    if ov_orders.protected(current.id, "status"):
                        ov_orders.release(current.id, "status")
                    current.status = status_change.value
                    current.raw_status = p.get("raw_status")
                    current.status_event_at = status_at or current.status_event_at
                    db.add(OrderStatusEvent(
                        id=uuid.uuid4(), store_id=ctx.store_id, order_id=current.id, raw_status=p.get("raw_status"),
                        normalized_status=status_change.value, event_at=status_at, source=StatusSource.IMPORT.value,
                        import_batch_id=ctx.batch_id, actor_id=ctx.actor_id))
                for it, lu in line_updates:
                    for attr, val in lu.items():
                        if ov_items.protected(it.id, attr):
                            ov_items.release(it.id, attr)
                        setattr(it, attr, val)
                for l in new_lines:
                    prod = products.get_or_create(l["sku"], l.get("product_name"))
                    db.add(OrderItem(
                        id=uuid.uuid4(), store_id=ctx.store_id, order_id=current.id, external_line_id=l["line_id"],
                        product_id=prod.id, quantity=l["quantity"], unit_sale_price=to_decimal(l["unit_sale_price"]),
                        line_discount=to_decimal(l.get("line_discount")) or Decimal("0"),
                        unit_cost_snapshot=prod.current_unit_cost, lost_quantity=l.get("lost_quantity")))
                current.last_import_batch_id = ctx.batch_id

            plan.apply = _update
        plans.append(plan)
    return plans


# ── Catalogue / coûts ───────────────────────────────────────────────────────────


def plan_products(ctx: PlanContext, groups: list[Group]) -> list[GroupPlan]:
    products = ProductCache(ctx, [g.payload["sku"] for g in groups])
    ov = Overrides(ctx.db, ctx.store_id, "product", [p.id for p in products.by_sku.values()])
    plans = []
    for g in groups_of(groups):
        p = g.payload
        plan = GroupPlan(g.key, g.lines, "unchanged")
        cur = products.existing(p["sku"])
        if cur is None:
            plan.action = "create"
            plan.changes = {"unit_cost": {"to": p.get("unit_cost")}}

            def _create(p=p) -> None:
                prod = products.get_or_create(p["sku"], p.get("name"))
                prod.variant = p.get("variant")
                prod.current_unit_cost = to_decimal(p.get("unit_cost"))
            plan.apply = _create
        else:
            upd: dict[str, Any] = {}
            for fld, attr in (("unit_cost", "current_unit_cost"), ("name", "name"), ("variant", "variant")):
                if fld in p:
                    new = to_decimal(p[fld]) if fld == "unit_cost" else p[fld]
                    old = getattr(cur, attr)
                    if not same(old, new) and check_override(plan, ctx, ov, cur.id, attr, old, new):
                        upd[attr] = new
                        plan.changes[attr] = {"from": jsonable(old), "to": jsonable(new)}
            if upd:
                plan.action = "update"
                if "current_unit_cost" in upd:
                    plan.warn("COST_NOT_RETROACTIVE", "unit_cost",
                              "Le nouveau coût s'applique aux prochaines commandes. Les commandes existantes gardent "
                              "leur coût ; utilisez « Appliquer le coût » pour les lignes sans coût.")

                def _update(cur=cur, upd=upd) -> None:
                    for attr, val in upd.items():
                        if ov.protected(cur.id, attr):
                            ov.release(cur.id, attr)
                        setattr(cur, attr, val)
                plan.apply = _update
        plans.append(plan)
    ctx.extra["products"] = products
    return plans


# ── Livraison ───────────────────────────────────────────────────────────────────

COST_FROM_DELIVERY = ("outbound_fee", "return_fee")
COD_FROM_DELIVERY = ("collected_amount", "withheld_fees")
DATES_FROM_DELIVERY = ("shipped_at", "delivered_at", "returned_at")


def plan_delivery(ctx: PlanContext, groups: list[Group]) -> list[GroupPlan]:
    db = ctx.db
    by_key = load_orders_by_key(ctx, [(g.payload["match"]["source"], g.payload["match"]["order_id"])
                                      for g in groups if "order_id" in g.payload["match"]])
    trackings = sorted({g.payload["match"]["tracking_id"] for g in groups if "tracking_id" in g.payload["match"]})
    by_tracking: dict[str, list[Order]] = defaultdict(list)
    for part in chunks(trackings):
        for o in db.execute(select(Order).where(Order.store_id == ctx.store_id, Order.tracking_id.in_(part))).scalars():
            by_tracking[o.tracking_id].append(o)  # type: ignore[index]
    matched: dict[str, Order] = {}
    plans: list[GroupPlan] = []
    for g in groups_of(groups):
        m = g.payload["match"]
        plan = GroupPlan(g.key, g.lines, "unchanged")
        if "order_id" in m:
            o = by_key.get((m["source"], m["order_id"]))
            if o is None:
                plan.error("UNMATCHED_ORDER", "order_id",
                           "Commande introuvable : importez d'abord les commandes ou vérifiez la source.")
        else:
            cands = by_tracking.get(m["tracking_id"], [])
            o = cands[0] if len(cands) == 1 else None
            if not cands:
                plan.error("UNMATCHED_ORDER", "tracking_id", "Aucune commande avec ce n° de suivi.")
            elif len(cands) > 1:
                plan.error("AMBIGUOUS_TRACKING", "tracking_id",
                           "Plusieurs commandes partagent ce n° de suivi : rapprochement manuel requis.")
        if o is not None:
            matched[g.key] = o
        plans.append(plan)

    ids = [o.id for o in matched.values()]
    costs = {c.order_id: c for part in chunks(ids) for c in db.execute(
        select(OrderCosts).where(OrderCosts.store_id == ctx.store_id, OrderCosts.order_id.in_(part))).scalars()}
    cods = {c.order_id: c for part in chunks(ids) for c in db.execute(
        select(OrderCod).where(OrderCod.store_id == ctx.store_id, OrderCod.order_id.in_(part))).scalars()}
    items: dict[uuid.UUID, list[OrderItem]] = defaultdict(list)
    for part in chunks(ids):
        for it in db.execute(select(OrderItem).where(OrderItem.store_id == ctx.store_id,
                                                     OrderItem.order_id.in_(part))).scalars():
            items[it.order_id].append(it)
    ov_orders = Overrides(db, ctx.store_id, "order", ids)
    ov_costs = Overrides(db, ctx.store_id, "order_costs", ids)
    ov_items = Overrides(db, ctx.store_id, "order_item", [it.id for v in items.values() for it in v])
    carriers = CarrierCache(ctx)
    ctx.extra["carriers"] = carriers
    seen_orders: dict[uuid.UUID, str] = {}

    for plan, g in zip(plans, groups_of(groups), strict=True):
        o = matched.get(g.key)
        if o is None:
            continue
        if o.id in seen_orders:
            plan.error("DUPLICATE_CONFLICT", "order_id",
                       f"Même commande rapprochée par deux lignes ({seen_orders[o.id]}).")
            continue
        seen_orders[o.id] = g.key
        p = g.payload
        ops: list = []
        incoming = S(p["status"])
        event_at = to_dt(p.get("event_at"))
        decision = decide_status(S(o.status), o.status_event_at, incoming, event_at)
        new_status: S | None = None
        if decision == StatusDecision.APPLY:
            if check_override(plan, ctx, ov_orders, o.id, "status", o.status, incoming.value):
                new_status = incoming
                plan.changes["status"] = {"from": o.status, "to": incoming.value}
        elif decision == StatusDecision.STALE:
            plan.warn("STALE_EVENT", "raw_status", "Événement plus ancien que l'état connu : statut ignoré.")
        elif decision == StatusDecision.CONFLICT:
            plan.warn("STATUS_CONFLICT", "raw_status",
                      f"Statut {incoming.value} incompatible avec {o.status} sans date comparable : non appliqué.")
        if p.get("carrier"):
            c = carriers.find(p["carrier"])
            if c is None or c.id != o.carrier_id:
                plan.changes["carrier"] = {"to": p["carrier"]}
                ops.append(lambda o=o, name=p["carrier"]: setattr(o, "carrier_id", carriers.get_or_create(name).id))
        if p.get("tracking_id") and o.tracking_id != p["tracking_id"]:
            if check_override(plan, ctx, ov_orders, o.id, "tracking_id", o.tracking_id, p["tracking_id"]):
                plan.changes["tracking_id"] = {"from": o.tracking_id, "to": p["tracking_id"]}
                ops.append(lambda o=o, v=p["tracking_id"]: setattr(o, "tracking_id", v))
        for fld in DATES_FROM_DELIVERY:
            if fld in p and not same(getattr(o, fld), to_dt(p[fld])):
                plan.changes[fld] = {"from": jsonable(getattr(o, fld)), "to": p[fld]}
                ops.append(lambda o=o, f=fld, v=to_dt(p[fld]): setattr(o, f, v))
        oc = costs.get(o.id)
        for fld in COST_FROM_DELIVERY:
            if fld not in p:
                continue
            old, new = (getattr(oc, fld) if oc else None), to_decimal(p[fld])
            if not same(old, new) and check_override(plan, ctx, ov_costs, o.id, fld, old, new):
                plan.changes[fld] = {"from": jsonable(old), "to": jsonable(new)}

                def _cost(o=o, f=fld, v=new, combined=bool(p.get("fees_combined"))) -> None:
                    c = costs.get(o.id)
                    if c is None:
                        c = OrderCosts(order_id=o.id, store_id=ctx.store_id, provenance={})
                        db.add(c)
                        costs[o.id] = c
                    if ov_costs.protected(o.id, f):
                        ov_costs.release(o.id, f)
                    setattr(c, f, v)
                    prov = dict(c.provenance or {})
                    prov[f] = {"kind": "CARRIER", "batch_id": str(ctx.batch_id), "combined": combined}
                    c.provenance = prov
                ops.append(_cost)
        od = cods.get(o.id)
        for fld in COD_FROM_DELIVERY:
            if fld not in p:
                continue
            old, new = (getattr(od, fld) if od else None), to_decimal(p[fld])
            if not same(old, new):
                plan.changes[fld] = {"from": jsonable(old), "to": jsonable(new)}

                def _cod(o=o, f=fld, v=new) -> None:
                    c = cods.get(o.id)
                    if c is None:
                        c = OrderCod(order_id=o.id, store_id=ctx.store_id, provenance={})
                        db.add(c)
                        cods[o.id] = c
                    setattr(c, f, v)
                    prov = dict(c.provenance or {})
                    prov[f] = {"kind": "CARRIER", "batch_id": str(ctx.batch_id)}
                    c.provenance = prov
                ops.append(_cod)
        if "goods_recovered" in p:
            final = new_status or S(o.status)
            if final in (S.REFUSED, S.RETURNED):
                for it in items.get(o.id, []):
                    lost = 0 if p["goods_recovered"] else it.quantity
                    if it.lost_quantity != lost and check_override(plan, ctx, ov_items, it.id, "lost_quantity",
                                                                    it.lost_quantity, lost):
                        plan.changes[f"lines[{it.external_line_id}].lost_quantity"] = {
                            "from": it.lost_quantity, "to": lost}
                        ops.append(lambda it=it, v=lost: setattr(it, "lost_quantity", v))
            else:
                plan.warn("RECOVERY_IGNORED", "goods_recovered",
                          "Récupération de marchandise ignorée : la commande n'est ni refusée ni retournée.")
        if new_status is not None:
            def _status(o=o, s=new_status, raw=p.get("raw_status"), at=event_at) -> None:
                if ov_orders.protected(o.id, "status"):
                    ov_orders.release(o.id, "status")
                o.status, o.raw_status = s.value, raw
                o.status_event_at = at or o.status_event_at
                db.add(OrderStatusEvent(
                    id=uuid.uuid4(), store_id=ctx.store_id, order_id=o.id, raw_status=raw, normalized_status=s.value,
                    event_at=at, source=StatusSource.IMPORT.value, import_batch_id=ctx.batch_id, actor_id=ctx.actor_id))
            ops.append(_status)
        if ops:
            plan.action = "update"

            def _apply(ops=ops, o=o) -> None:
                for op in ops:
                    op()
                o.last_import_batch_id = ctx.batch_id
            plan.apply = _apply
    return plans


# ── Publicité ───────────────────────────────────────────────────────────────────


def plan_ad_spend(ctx: PlanContext, groups: list[Group]) -> list[GroupPlan]:
    db = ctx.db
    products = ProductCache(ctx, [g.payload["sku"] for g in groups if g.payload.get("sku")])
    dates = sorted({g.payload["spend_date"] for g in groups})
    existing: dict[tuple, AdSpend] = {}
    levels: dict[tuple, set[bool]] = defaultdict(set)
    if dates:
        for a in db.execute(select(AdSpend).where(
                AdSpend.store_id == ctx.store_id,
                AdSpend.spend_date.between(date.fromisoformat(dates[0]), date.fromisoformat(dates[-1])))).scalars():
            existing[(a.spend_date.isoformat(), a.channel, a.campaign_key, a.product_id, a.source_reference)] = a
            levels[(a.spend_date.isoformat(), a.channel, a.campaign_key)].add(
                a.product_id is None and a.source_reference is None)
    coverages = db.execute(select(AdCoverage).where(
        AdCoverage.store_id == ctx.store_id, AdCoverage.invalidated_at.is_(None))).scalars().all()
    touched_dates: set[date] = set()
    plans = []
    for g in groups_of(groups):
        p = g.payload
        plan = GroupPlan(g.key, g.lines, "unchanged")
        prod = None
        if p.get("sku"):
            prod = products.existing(p["sku"])
            if prod is None:
                plan.error("UNKNOWN_SKU", "sku", "SKU inconnu : importez d'abord le catalogue ou laissez vide.")
                plans.append(plan)
                continue
        aggregate = p.get("sku") is None and p.get("source_reference") is None
        base = (p["spend_date"], p["channel"], p["campaign_key"])
        if levels.get(base) and (not aggregate) in levels[base] and aggregate not in levels[base]:
            plan.error("AGGREGATE_DETAIL_OVERLAP", "sku",
                       "Des dépenses d'un autre niveau (total / détail) existent déjà pour cette campagne et ce jour.")
            plans.append(plan)
            continue
        key = (*base, prod.id if prod else None, p.get("source_reference"))
        cur = existing.get(key)
        amount = to_decimal(p["amount"])
        d = date.fromisoformat(p["spend_date"])
        if cur is None:
            plan.action = "create"
            plan.changes = {"amount": {"to": p["amount"]}}

            def _create(p=p, prod=prod, amount=amount, d=d) -> None:
                db.add(AdSpend(id=uuid.uuid4(), store_id=ctx.store_id, spend_date=d, channel=p["channel"],
                               campaign_key=p["campaign_key"], product_id=prod.id if prod else None,
                               source_reference=p.get("source_reference"), amount=amount,
                               import_batch_id=ctx.batch_id))
            plan.apply = _create
            touched_dates.add(d)
        elif not same(cur.amount, amount):
            plan.action = "update"
            plan.changes = {"amount": {"from": jsonable(cur.amount), "to": p["amount"]}}

            def _update(cur=cur, amount=amount) -> None:
                cur.amount = amount
                cur.import_batch_id = ctx.batch_id
            plan.apply = _update
            touched_dates.add(d)
        plans.append(plan)

    invalidated = [c for c in coverages if any(c.start_date <= d <= c.end_date for d in touched_dates)]
    if invalidated:
        ctx.extra["coverage_invalidated"] = [(c.start_date.isoformat(), c.end_date.isoformat()) for c in invalidated]
        first = next((pl for pl in plans if pl.apply), None)
        if first is not None:
            inner = first.apply

            def _with_invalidation(inner=inner) -> None:
                inner()  # type: ignore[misc]
                for c in invalidated:
                    c.invalidated_at = _now(ctx)
                    c.invalidation_reason = "Dépenses modifiées par un import : confirmez à nouveau la période."
            first.apply = _with_invalidation
            first.warn("AD_COVERAGE_INVALIDATED", None,
                       "Des dépenses changent sur une période déjà confirmée : la confirmation sera à refaire.")
    return plans


# ── Versements ──────────────────────────────────────────────────────────────────


def plan_settlements(ctx: PlanContext, groups: list[Group]) -> list[GroupPlan]:
    db = ctx.db
    carriers = CarrierCache(ctx)
    ctx.extra["carriers"] = carriers
    existing = {(s.carrier_id, s.external_reference): s for s in db.execute(
        select(Settlement).where(Settlement.store_id == ctx.store_id)).scalars()}
    plans = []
    for g in groups_of(groups):
        p = g.payload
        plan = GroupPlan(g.key, g.lines, "unchanged")
        c = carriers.find(p["carrier"])
        cur = existing.get((c.id, p["settlement_ref"])) if c else None
        if cur is None:
            plan.action = "create"
            plan.changes = {"received_amount": {"to": p["received_amount"]}}

            def _create(p=p) -> None:
                db.add(Settlement(id=uuid.uuid4(), store_id=ctx.store_id,
                                  carrier_id=carriers.get_or_create(p["carrier"]).id,
                                  external_reference=p["settlement_ref"],
                                  received_at=date.fromisoformat(p["settlement_date"]),
                                  received_amount=to_decimal(p["received_amount"]), note=p.get("note"),
                                  import_batch_id=ctx.batch_id))
            plan.apply = _create
        elif not same(cur.received_amount, to_decimal(p["received_amount"])) or \
                cur.received_at.isoformat() != p["settlement_date"]:
            plan.error("DUPLICATE_CONFLICT", "received_amount",
                       "Ce versement existe déjà avec un montant ou une date différents : vérifiez le relevé "
                       "(aucune modification silencieuse d'un montant reçu).")
        plans.append(plan)
    return plans


def plan_allocations(ctx: PlanContext, groups: list[Group]) -> list[GroupPlan]:
    db = ctx.db
    carriers = CarrierCache(ctx)
    settlements = {(s.carrier_id, s.external_reference): s for s in db.execute(
        select(Settlement).where(Settlement.store_id == ctx.store_id).with_for_update()).scalars()}
    orders = load_orders_by_key(ctx, [(g.payload["source"], g.payload["order_id"]) for g in groups])
    sums = dict(db.execute(select(SettlementAllocation.settlement_id, func.sum(SettlementAllocation.allocated_amount))
                           .where(SettlementAllocation.store_id == ctx.store_id)
                           .group_by(SettlementAllocation.settlement_id)).all())
    existing = {(a.settlement_id, a.allocation_reference): a for a in db.execute(
        select(SettlementAllocation).where(SettlementAllocation.store_id == ctx.store_id)).scalars()}
    running: dict[uuid.UUID, Decimal] = {k: money(v) for k, v in sums.items()}
    plans = []
    for g in groups_of(groups):
        p = g.payload
        plan = GroupPlan(g.key, g.lines, "unchanged")
        c = carriers.find(p["carrier"])
        s = settlements.get((c.id, p["settlement_ref"])) if c else None
        o = orders.get((p["source"], p["order_id"]))
        if s is None:
            plan.error("UNMATCHED_SETTLEMENT", "settlement_ref", "Versement introuvable : importez-le d'abord.")
        elif o is None:
            plan.error("UNMATCHED_ORDER", "order_id", "Commande introuvable.")
        if plan.action == "rejected":
            plans.append(plan)
            continue
        amount = to_decimal(p["allocated_amount"])
        cur = existing.get((s.id, p["allocation_ref"]))  # type: ignore[union-attr]
        if cur is not None:
            if not same(cur.allocated_amount, amount) or cur.order_id != o.id:  # type: ignore[union-attr]
                plan.error("DUPLICATE_CONFLICT", "allocated_amount",
                           "Allocation déjà importée avec un autre montant ou une autre commande.")
            plans.append(plan)
            continue
        total = money(running.get(s.id, Decimal("0")) + amount)  # type: ignore[union-attr]
        if total > s.received_amount:  # type: ignore[union-attr]
            plan.error("ALLOCATION_EXCEEDS_SETTLEMENT", "allocated_amount",
                       f"Le total alloué ({total} MAD) dépasserait le montant reçu ({s.received_amount} MAD).")  # type: ignore[union-attr]
            plans.append(plan)
            continue
        if total < 0:
            plan.error("INVALID_ALLOCATION", "allocated_amount", "La correction rendrait le total alloué négatif.")
            plans.append(plan)
            continue
        running[s.id] = total  # type: ignore[union-attr]
        plan.action = "create"
        plan.changes = {"allocated_amount": {"to": p["allocated_amount"]}}

        def _create(p=p, s=s, o=o, amount=amount) -> None:
            db.add(SettlementAllocation(
                id=uuid.uuid4(), store_id=ctx.store_id, settlement_id=s.id, order_id=o.id,  # type: ignore[union-attr]
                allocation_reference=p["allocation_ref"], allocated_amount=amount, is_correction=amount < 0,
                note=p.get("note"), actor_id=ctx.actor_id, import_batch_id=ctx.batch_id))
        plan.apply = _create
        plans.append(plan)
    return plans


PLANNERS = {
    "ORDERS": plan_orders,
    "PRODUCTS": plan_products,
    "DELIVERY": plan_delivery,
    "AD_SPEND": plan_ad_spend,
    "SETTLEMENTS": plan_settlements,
    "SETTLEMENT_ALLOCATIONS": plan_allocations,
}
