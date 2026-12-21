"""Imports, erreurs d'import, corrections manuelles, audit et leads."""

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.domain.enums import ImportState, ImportType, LeadState
from app.models.base import Base, UUIDPk, enum_check, utcnow


class ImportBatch(UUIDPk, Base):
    __tablename__ = "import_batches"
    store_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("stores.id", ondelete="CASCADE"))
    type: Mapped[str] = mapped_column(String(32))
    source: Mapped[str] = mapped_column(String(60))
    checksum: Mapped[str] = mapped_column(String(64))  # SHA-256 du fichier
    mapping: Mapped[dict] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"))
    options: Mapped[dict] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"))
    state: Mapped[str] = mapped_column(String(16))
    summary: Mapped[dict] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"))
    row_count: Mapped[int | None] = mapped_column(Integer)
    actor_id: Mapped[uuid.UUID | None]
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, server_default=func.now())
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        CheckConstraint(enum_check("type", ImportType), name="type"),
        CheckConstraint(enum_check("state", ImportState), name="state"),
        Index("ix_import_batches_store_created", "store_id", "created_at"),
    )


class ImportStagedGroup(UUIDPk, Base):
    """Groupe normalisé (sans PII, colonnes mappées uniquement) en attente de validation.

    Supprimé à la validation ou à l'expiration du brouillon. Le fichier brut n'est jamais stocké.
    """

    __tablename__ = "import_staged_groups"
    store_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("stores.id", ondelete="CASCADE"))
    batch_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("import_batches.id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(Integer)
    group_key: Mapped[str] = mapped_column(String(300))
    line_indexes: Mapped[list] = mapped_column(JSONB)
    payload: Mapped[dict] = mapped_column(JSONB)

    __table_args__ = (
        UniqueConstraint("batch_id", "group_key"),
        Index("ix_import_staged_groups_batch", "batch_id", "position"),
    )


class ImportErrorRow(UUIDPk, Base):
    __tablename__ = "import_errors"
    store_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("stores.id", ondelete="CASCADE"))
    batch_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("import_batches.id", ondelete="CASCADE"))
    group_key: Mapped[str | None] = mapped_column(String(200))
    line_index: Mapped[int | None] = mapped_column(Integer)
    severity: Mapped[str] = mapped_column(String(8), default="ERROR", server_default="ERROR")
    error_code: Mapped[str] = mapped_column(String(48))
    # PARSE = détecté à la lecture du fichier ; PLAN = détecté au rapprochement avec la base
    stage: Mapped[str] = mapped_column(String(8), default="PARSE", server_default="PARSE")
    field_name: Mapped[str | None] = mapped_column(String(80))
    # Message sûr, sans valeur brute ni PII.
    safe_message: Mapped[str] = mapped_column(String(500))

    __table_args__ = (
        CheckConstraint("severity IN ('ERROR', 'WARNING')", name="severity"),
        Index("ix_import_errors_batch", "batch_id", "line_index"),
    )


class ManualOverride(UUIDPk, Base):
    """Champ corrigé manuellement : protégé contre l'écrasement silencieux à la réimportation."""

    __tablename__ = "manual_overrides"
    store_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("stores.id", ondelete="CASCADE"))
    entity_type: Mapped[str] = mapped_column(String(40))
    entity_id: Mapped[uuid.UUID]
    field: Mapped[str] = mapped_column(String(80))
    value: Mapped[dict | None] = mapped_column(JSONB)
    reason: Mapped[str | None] = mapped_column(String(500))
    actor_id: Mapped[uuid.UUID | None]
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, server_default=func.now()
    )

    __table_args__ = (
        UniqueConstraint("entity_type", "entity_id", "field"),
        Index("ix_manual_overrides_store_entity", "store_id", "entity_type", "entity_id"),
    )


class AuditEvent(UUIDPk, Base):
    __tablename__ = "audit_events"
    store_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("stores.id", ondelete="CASCADE"))
    actor_id: Mapped[uuid.UUID | None]
    action: Mapped[str] = mapped_column(String(60))
    entity_type: Mapped[str] = mapped_column(String(40))
    entity_id: Mapped[uuid.UUID | None]
    # {champ: {"from": ..., "to": ...}} — jamais de PII.
    changed_fields: Mapped[dict] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"))
    request_id: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, server_default=func.now())

    __table_args__ = (
        Index("ix_audit_events_store_created", "store_id", "created_at"),
        Index("ix_audit_events_entity", "entity_type", "entity_id"),
    )


class Lead(UUIDPk, Base):
    """Demande d'accès pilote. Coordonnées professionnelles minimales + consentement."""

    __tablename__ = "leads"
    business_name: Mapped[str] = mapped_column(String(160))
    contact_name: Mapped[str] = mapped_column(String(120))
    contact_email: Mapped[str] = mapped_column(String(254))
    store_name: Mapped[str | None] = mapped_column(String(160))
    approximate_volume: Mapped[str] = mapped_column(String(32))
    message: Mapped[str | None] = mapped_column(String(1000))
    consent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    state: Mapped[str] = mapped_column(String(16), default=LeadState.NEW.value, server_default=LeadState.NEW.value)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, server_default=func.now())

    __table_args__ = (
        CheckConstraint(enum_check("state", LeadState), name="state"),
        Index("ix_leads_created", "created_at"),
    )
