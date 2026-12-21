"""Publicité : liste, saisie manuelle, modification, suppression ; invalidation des couvertures confirmées."""

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import and_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ApiError, not_found
from app.core.logging import request_id_var
from app.domain.enums import AdChannel
from app.domain.money import ZERO, money
from app.domain.period import Period
from app.models import AdCoverage, AdSpend, AuditEvent, Product
from app.services.analytics.loader import coverage_state
from app.services.analytics.serialize import out
from app.services.api_access import StoreAccessLike


def _row(a: AdSpend, sku: str | None) -> dict[str, Any]:
    return {"id": str(a.id), "spend_date": a.spend_date.isoformat(), "channel": a.channel,
            "campaign_key": a.campaign_key, "sku": sku, "source_reference": a.source_reference,
            "amount": out(a.amount), "origin": "IMPORT" if a.import_batch_id else "MANUAL"}


def list_spend(db: Session, access: StoreAccessLike, period: Period, channel: AdChannel | None) -> dict[str, Any]:
    q = select(AdSpend, Product.sku).outerjoin(
        Product, and_(Product.id == AdSpend.product_id, Product.store_id == AdSpend.store_id)).where(
        AdSpend.store_id == access.store_id, AdSpend.spend_date >= period.start, AdSpend.spend_date <= period.end)
    if channel:
        q = q.where(AdSpend.channel == channel.value)
    rows = list(db.execute(q.order_by(AdSpend.spend_date.desc(), AdSpend.channel, AdSpend.campaign_key)))
    by_channel: dict[str, Decimal] = {}
    by_campaign: dict[tuple[str, str], Decimal] = {}
    unallocated = ZERO
    for a, sku in rows:
        by_channel[a.channel] = money(by_channel.get(a.channel, ZERO) + a.amount)
        k = (a.channel, a.campaign_key)
        by_campaign[k] = money(by_campaign.get(k, ZERO) + a.amount)
        if sku is None:
            unallocated = money(unallocated + a.amount)
    total = money(sum(by_channel.values(), ZERO))
    state, confirmations = coverage_state(db, access.store, period)
    all_conf = db.execute(select(AdCoverage).where(AdCoverage.store_id == access.store_id)
                          .order_by(AdCoverage.confirmed_at.desc()).limit(50)).scalars()
    return {
        "items": [_row(a, sku) for a, sku in rows[:1000]], "count": len(rows), "truncated": len(rows) > 1000,
        "total": out(total), "unallocated": out(unallocated),
        "by_channel": [{"channel": c, "amount": out(v)} for c, v in sorted(by_channel.items())],
        "by_campaign": [{"channel": c, "campaign_key": k, "amount": out(v)}
                        for (c, k), v in sorted(by_campaign.items(), key=lambda x: -x[1])][:50],
        "coverage": {"state": state.value, "confirmations": confirmations},
        "coverage_history": [{"id": str(c.id), "start": c.start_date.isoformat(), "end": c.end_date.isoformat(),
                              "status": c.coverage_status, "confirmed_at": out(c.confirmed_at),
                              "invalidated_at": out(c.invalidated_at), "invalidation_reason": c.invalidation_reason}
                             for c in all_conf],
    }


def _invalidate(db: Session, access: StoreAccessLike, days: set[date]) -> int:
    n = 0
    for c in db.execute(select(AdCoverage).where(AdCoverage.store_id == access.store_id,
                                                 AdCoverage.invalidated_at.is_(None))).scalars():
        if any(c.start_date <= d <= c.end_date for d in days):
            c.invalidated_at = datetime.now(UTC)
            c.invalidation_reason = "Dépenses modifiées manuellement : confirmez à nouveau la période."
            n += 1
    return n


def _overlap(db: Session, access: StoreAccessLike, d: date, channel: str, campaign: str, has_sku: bool,
             exclude: uuid.UUID | None = None) -> bool:
    """Un même jour/canal/campagne ne peut pas mélanger total campagne et détail par SKU."""
    q = select(AdSpend.id).where(AdSpend.store_id == access.store_id, AdSpend.spend_date == d,
                                 AdSpend.channel == channel, AdSpend.campaign_key == campaign,
                                 AdSpend.product_id.is_(None) if has_sku else AdSpend.product_id.is_not(None))
    if exclude:
        q = q.where(AdSpend.id != exclude)
    return db.execute(q.limit(1)).first() is not None


def _audit(db: Session, access: StoreAccessLike, action: str, entity_id: uuid.UUID, changed: dict) -> None:
    db.add(AuditEvent(store_id=access.store_id, actor_id=access.user.id, action=action, entity_type="ad_spend",
                      entity_id=entity_id, changed_fields=changed, request_id=request_id_var.get()))


def create_spend(db: Session, access: StoreAccessLike, spend_date: date, channel: AdChannel, campaign_key: str,
                 amount: Decimal, sku: str | None, source_reference: str | None) -> dict[str, Any]:
    product_id = None
    if sku:
        p = db.execute(select(Product).where(Product.store_id == access.store_id, Product.sku == sku)).scalar_one_or_none()
        if p is None:
            raise ApiError(422, "UNKNOWN_SKU", "SKU inconnu : créez d'abord le produit (import des coûts).",
                           [{"field": "sku", "message": "SKU inconnu."}])
        product_id = p.id
    if _overlap(db, access, spend_date, channel.value, campaign_key, bool(sku)):
        raise ApiError(409, "AGGREGATE_DETAIL_OVERLAP",
                       "Cette campagne a déjà une dépense de l'autre niveau (total campagne / détail SKU) ce jour-là.")
    a = AdSpend(id=uuid.uuid4(), store_id=access.store_id, spend_date=spend_date, channel=channel.value,
                campaign_key=campaign_key, product_id=product_id, source_reference=source_reference,
                amount=money(amount))
    db.add(a)
    try:
        db.flush()
    except IntegrityError as e:
        raise ApiError(409, "DUPLICATE", "Une dépense existe déjà pour ce jour, ce canal, cette campagne et ce SKU.") from e
    inv = _invalidate(db, access, {spend_date})
    _audit(db, access, "ad_spend.created", a.id, {"amount": out(a.amount), "coverage_invalidated": inv})
    db.flush()
    return {**_row(a, sku), "coverage_invalidated": inv}


def _get(db: Session, access: StoreAccessLike, spend_id: uuid.UUID) -> AdSpend:
    a = db.execute(select(AdSpend).where(AdSpend.store_id == access.store_id, AdSpend.id == spend_id)).scalar_one_or_none()
    if a is None:
        raise not_found("Dépense introuvable.")
    return a


def update_spend(db: Session, access: StoreAccessLike, spend_id: uuid.UUID, amount: Decimal) -> dict[str, Any]:
    a = _get(db, access, spend_id)
    old = a.amount
    a.amount = money(amount)
    inv = _invalidate(db, access, {a.spend_date}) if old != a.amount else 0
    _audit(db, access, "ad_spend.updated", a.id, {"amount": {"from": out(old), "to": out(a.amount)},
                                                 "coverage_invalidated": inv})
    db.flush()
    sku = db.execute(select(Product.sku).where(Product.id == a.product_id)).scalar() if a.product_id else None
    return {**_row(a, sku), "coverage_invalidated": inv}


def delete_spend(db: Session, access: StoreAccessLike, spend_id: uuid.UUID) -> None:
    a = _get(db, access, spend_id)
    inv = _invalidate(db, access, {a.spend_date})
    _audit(db, access, "ad_spend.deleted", a.id, {"amount": out(a.amount), "spend_date": a.spend_date.isoformat(),
                                                 "channel": a.channel, "campaign_key": a.campaign_key,
                                                 "coverage_invalidated": inv})
    db.delete(a)
    db.flush()
