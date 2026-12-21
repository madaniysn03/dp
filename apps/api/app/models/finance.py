"""Dépenses publicitaires, couverture, versements et allocations."""

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.domain.enums import AdChannel, AdCoverageStatus
from app.models.base import Base, Timestamps, UUIDPk, enum_check, utcnow


class AdSpend(UUIDPk, Timestamps, Base):
    __tablename__ = "ad_spend"
    store_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("stores.id", ondelete="CASCADE"))
    spend_date: Mapped[date] = mapped_column(Date)
    channel: Mapped[str] = mapped_column(String(16))
    campaign_key: Mapped[str] = mapped_column(String(200))
    # NULL = dépense non allouée à un produit.
    product_id: Mapped[uuid.UUID | None]
    # Référence / niveau source (ex. "adset:123"). NULL = aucune.
    source_reference: Mapped[str | None] = mapped_column(String(200))
    amount: Mapped[Decimal]
    import_batch_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("import_batches.id", ondelete="SET NULL"))

    __table_args__ = (
        # Clé métier canonique, robuste aux NULL (PostgreSQL 15+ : NULLS NOT DISTINCT).
        UniqueConstraint(
            "store_id", "spend_date", "channel", "campaign_key", "product_id", "source_reference",
            name="uq_ad_spend_business_key", postgresql_nulls_not_distinct=True,
        ),
        ForeignKeyConstraint(
            ["product_id", "store_id"], ["products.id", "products.store_id"],
            name="fk_ad_spend_product_store", ondelete="RESTRICT",
        ),
        CheckConstraint(enum_check("channel", AdChannel), name="channel"),
        CheckConstraint("amount >= 0", name="amount_non_negative"),
        CheckConstraint("length(trim(campaign_key)) > 0", name="campaign_not_blank"),
        Index("ix_ad_spend_store_date", "store_id", "spend_date"),
    )


class AdCoverage(UUIDPk, Base):
    """Confirmation d'exhaustivité des dépenses publicitaires sur une période.

    Une modification de dépense dans une période confirmée invalide la confirmation
    (invalidated_at renseigné) : l'utilisateur doit reconfirmer.
    """

    __tablename__ = "ad_coverage"
    store_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("stores.id", ondelete="CASCADE"))
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    coverage_status: Mapped[str] = mapped_column(String(24))
    confirmed_by: Mapped[uuid.UUID | None]
    confirmed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, server_default=func.now())
    invalidated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    invalidation_reason: Mapped[str | None] = mapped_column(String(200))

    __table_args__ = (
        CheckConstraint("end_date >= start_date", name="date_order"),
        CheckConstraint(enum_check("coverage_status", AdCoverageStatus), name="status"),
        Index("ix_ad_coverage_store_dates", "store_id", "start_date", "end_date"),
    )


class Settlement(UUIDPk, Timestamps, Base):
    __tablename__ = "settlements"
    store_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("stores.id", ondelete="CASCADE"))
    carrier_id: Mapped[uuid.UUID]
    external_reference: Mapped[str] = mapped_column(String(120))
    received_at: Mapped[date] = mapped_column(Date)
    received_amount: Mapped[Decimal]
    note: Mapped[str | None] = mapped_column(String(500))
    import_batch_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("import_batches.id", ondelete="SET NULL"))

    __table_args__ = (
        UniqueConstraint("store_id", "carrier_id", "external_reference"),
        UniqueConstraint("id", "store_id", name="uq_settlements_id_store"),
        ForeignKeyConstraint(
            ["carrier_id", "store_id"], ["carriers.id", "carriers.store_id"],
            name="fk_settlements_carrier_store", ondelete="RESTRICT",
        ),
        CheckConstraint("received_amount >= 0", name="amount_non_negative"),
        Index("ix_settlements_store_received", "store_id", "received_at"),
    )


class SettlementAllocation(UUIDPk, Base):
    """Allocation d'une partie d'un versement à une commande.

    Montant positif ; un montant négatif n'est admis que comme correction explicite
    (is_correction + note). La somme des allocations ≤ montant reçu est contrôlée
    transactionnellement par le service (verrou sur le versement).
    """

    __tablename__ = "settlement_allocations"
    store_id: Mapped[uuid.UUID]
    settlement_id: Mapped[uuid.UUID]
    order_id: Mapped[uuid.UUID]
    allocation_reference: Mapped[str] = mapped_column(String(120))
    allocated_amount: Mapped[Decimal]
    is_correction: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    note: Mapped[str | None] = mapped_column(Text)
    actor_id: Mapped[uuid.UUID | None]
    import_batch_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("import_batches.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, server_default=func.now())

    __table_args__ = (
        UniqueConstraint("settlement_id", "allocation_reference"),
        ForeignKeyConstraint(
            ["settlement_id", "store_id"], ["settlements.id", "settlements.store_id"],
            name="fk_settlement_allocations_settlement_store", ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["order_id", "store_id"], ["orders.id", "orders.store_id"],
            name="fk_settlement_allocations_order_store", ondelete="CASCADE",
        ),
        CheckConstraint("allocated_amount <> 0", name="amount_non_zero"),
        CheckConstraint(
            "allocated_amount > 0 OR (is_correction AND note IS NOT NULL)", name="negative_only_correction"
        ),
        Index("ix_settlement_allocations_order", "order_id"),
    )
