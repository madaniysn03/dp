"""Confirmation d'exhaustivité des dépenses publicitaires sur une période."""

import uuid
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import ApiError, not_found
from app.core.logging import request_id_var
from app.domain.enums import AdCoverageStatus
from app.models import AdCoverage, AdSpend, AuditEvent
from app.services.api_access import StoreAccessLike


def confirm(db: Session, access: StoreAccessLike, start: date, end: date, status: AdCoverageStatus) -> dict[str, Any]:
    if end < start or (end - start).days > 366:
        raise ApiError(422, "INVALID_PERIOD", "Période invalide (366 jours maximum).")
    total = db.execute(select(func.coalesce(func.sum(AdSpend.amount), 0)).where(
        AdSpend.store_id == access.store_id, AdSpend.spend_date >= start, AdSpend.spend_date <= end)).scalar_one()
    if status == AdCoverageStatus.CONFIRMED_NONE and total > 0:
        raise ApiError(409, "AD_COVERAGE_CONFLICT",
                       f"Des dépenses ({total} DH) existent sur cette période : impossible de confirmer « aucune dépense ».")
    row = AdCoverage(id=uuid.uuid4(), store_id=access.store_id, start_date=start, end_date=end,
                     coverage_status=status.value, confirmed_by=access.user.id)
    db.add(row)
    db.add(AuditEvent(store_id=access.store_id, actor_id=access.user.id, action="ad_coverage.confirmed",
                      entity_type="ad_coverage", entity_id=row.id,
                      changed_fields={"start": start.isoformat(), "end": end.isoformat(), "status": status.value,
                                      "total_at_confirmation": str(total)},
                      request_id=request_id_var.get()))
    db.flush()
    return {"id": str(row.id), "start": start.isoformat(), "end": end.isoformat(), "status": status.value}


def invalidate(db: Session, access: StoreAccessLike, coverage_id: uuid.UUID) -> None:
    row = db.execute(select(AdCoverage).where(AdCoverage.store_id == access.store_id,
                                              AdCoverage.id == coverage_id)).scalar_one_or_none()
    if row is None:
        raise not_found("Confirmation introuvable.")
    if row.invalidated_at is None:
        row.invalidated_at = datetime.now(UTC)
        row.invalidation_reason = "Annulée par l'utilisateur"
        db.add(AuditEvent(store_id=access.store_id, actor_id=access.user.id, action="ad_coverage.invalidated",
                          entity_type="ad_coverage", entity_id=row.id, changed_fields={},
                          request_id=request_id_var.get()))
        db.flush()
