"""Demandes d'accès pilote : stockage minimal, aucun envoi d'email (non configuré, donc non simulé)."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import insert
from sqlalchemy.orm import Session

from app.domain.enums import LeadState
from app.models import Lead


def create_lead(db: Session, *, business_name: str, contact_name: str, contact_email: str, store_name: str | None,
                approximate_volume: str, message: str | None) -> None:
    now = datetime.now(UTC)
    # INSERT sans RETURNING : le rôle applicatif n'a que le droit d'insertion (lecture réservée à l'exploitant).
    db.execute(insert(Lead).values(
        id=uuid.uuid4(), business_name=business_name, contact_name=contact_name, contact_email=contact_email.lower(),
        store_name=store_name, approximate_volume=approximate_volume, message=message, consent_at=now,
        state=LeadState.NEW.value, created_at=now,
    ))
