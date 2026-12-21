"""Commandes, lignes, coûts, historique de statuts et données COD.

Toutes les tables enfants portent store_id avec une clé étrangère composite
(parent_id, store_id) : une ligne ne peut jamais référencer une entité d'une autre boutique.
"""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.domain.enums import OrderStatus, StatusSource
from app.models.base import Base, Timestamps, UUIDPk, enum_check, utcnow

_MONEY_NN = "{c} IS NULL OR {c} >= 0"


def _nn(*cols: str) -> list[CheckConstraint]:
    return [CheckConstraint(_MONEY_NN.format(c=c), name=f"{c}_non_negative") for c in cols]


class Order(UUIDPk, Timestamps, Base):
    __tablename__ = "orders"
    store_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("stores.id", ondelete="CASCADE"))
    source: Mapped[str] = mapped_column(String(60))
    external_order_id: Mapped[str] = mapped_column(String(120))
    created_at_source: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(16))
    raw_status: Mapped[str | None] = mapped_column(String(120))
    status_event_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Remise de niveau commande et frais de livraison facturés au client : 0 = non applicable.
    discount: Mapped[Decimal] = mapped_column(default=Decimal("0"), server_default=text("0"))
    shipping_charge: Mapped[Decimal] = mapped_column(default=Decimal("0"), server_default=text("0"))
    # NULL = remboursement inconnu ; 0 = aucun remboursement, confirmé.
    refund_amount: Mapped[Decimal | None]
    carrier_id: Mapped[uuid.UUID | None]
    tracking_id: Mapped[str | None] = mapped_column(String(120))
    channel: Mapped[str | None] = mapped_column(String(16))
    campaign_key: Mapped[str | None] = mapped_column(String(200))
    shipped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    returned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_import_batch_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("import_batches.id", ondelete="SET NULL")
    )

    __table_args__ = (
        UniqueConstraint("store_id", "source", "external_order_id"),
        UniqueConstraint("id", "store_id", name="uq_orders_id_store"),
        ForeignKeyConstraint(
            ["carrier_id", "store_id"], ["carriers.id", "carriers.store_id"],
            name="fk_orders_carrier_store", ondelete="RESTRICT",
        ),
        CheckConstraint(enum_check("status", OrderStatus), name="status"),
        CheckConstraint("discount >= 0", name="discount_non_negative"),
        CheckConstraint("shipping_charge >= 0", name="shipping_non_negative"),
        *_nn("refund_amount"),
        CheckConstraint("length(trim(external_order_id)) > 0", name="external_id_not_blank"),
        Index("ix_orders_store_created", "store_id", "created_at_source"),
        Index("ix_orders_store_status", "store_id", "status"),
        Index("ix_orders_store_tracking", "store_id", "tracking_id", postgresql_where=text("tracking_id IS NOT NULL")),
    )


class OrderItem(UUIDPk, Base):
    __tablename__ = "order_items"
    store_id: Mapped[uuid.UUID]
    order_id: Mapped[uuid.UUID]
    external_line_id: Mapped[str] = mapped_column(String(120))
    product_id: Mapped[uuid.UUID]
    quantity: Mapped[int] = mapped_column(Integer)
    unit_sale_price: Mapped[Decimal]
    line_discount: Mapped[Decimal] = mapped_column(default=Decimal("0"), server_default=text("0"))
    # Snapshot du coût au moment de l'import / application explicite. NULL = inconnu.
    unit_cost_snapshot: Mapped[Decimal | None]
    # Unités non récupérables / non revendables (REFUSED / RETURNED). NULL = inconnu.
    lost_quantity: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, server_default=func.now()
    )

    __table_args__ = (
        UniqueConstraint("order_id", "external_line_id"),
        ForeignKeyConstraint(
            ["order_id", "store_id"], ["orders.id", "orders.store_id"],
            name="fk_order_items_order_store", ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["product_id", "store_id"], ["products.id", "products.store_id"],
            name="fk_order_items_product_store", ondelete="RESTRICT",
        ),
        CheckConstraint("quantity > 0", name="quantity_positive"),
        CheckConstraint("unit_sale_price >= 0", name="price_non_negative"),
        CheckConstraint("line_discount >= 0 AND line_discount <= quantity * unit_sale_price", name="line_discount_bounds"),
        *_nn("unit_cost_snapshot"),
        CheckConstraint("lost_quantity IS NULL OR (lost_quantity >= 0 AND lost_quantity <= quantity)", name="lost_bounds"),
        Index("ix_order_items_store_product", "store_id", "product_id"),
    )


class OrderCosts(Base):
    """Coûts directs de la commande. NULL = inconnu ; 0 = non applicable / nul confirmé.

    provenance : {champ: {"kind": "IMPORT"|"MANUAL"|"DEFAULT_ESTIMATE"|"CARRIER", "batch_id"?, "at"}}
    """

    __tablename__ = "order_costs"
    order_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    store_id: Mapped[uuid.UUID]
    outbound_fee: Mapped[Decimal | None]
    return_fee: Mapped[Decimal | None]
    packaging_fee: Mapped[Decimal | None]
    commission: Mapped[Decimal | None]
    other_variable_cost: Mapped[Decimal | None]
    provenance: Mapped[dict] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, server_default=func.now()
    )

    __table_args__ = (
        ForeignKeyConstraint(
            ["order_id", "store_id"], ["orders.id", "orders.store_id"],
            name="fk_order_costs_order_store", ondelete="CASCADE",
        ),
        *_nn("outbound_fee", "return_fee", "packaging_fee", "commission", "other_variable_cost"),
    )


class OrderStatusEvent(UUIDPk, Base):
    __tablename__ = "order_status_events"
    store_id: Mapped[uuid.UUID]
    order_id: Mapped[uuid.UUID]
    raw_status: Mapped[str | None] = mapped_column(String(120))
    normalized_status: Mapped[str] = mapped_column(String(16))
    event_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    source: Mapped[str] = mapped_column(String(16))
    import_batch_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("import_batches.id", ondelete="SET NULL"))
    actor_id: Mapped[uuid.UUID | None]
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, server_default=func.now())

    __table_args__ = (
        ForeignKeyConstraint(
            ["order_id", "store_id"], ["orders.id", "orders.store_id"],
            name="fk_order_status_events_order_store", ondelete="CASCADE",
        ),
        CheckConstraint(enum_check("normalized_status", OrderStatus), name="status"),
        CheckConstraint(enum_check("source", StatusSource), name="source"),
        Index("ix_order_status_events_order", "order_id", "created_at"),
    )


class OrderCod(Base):
    """Données de trésorerie COD de la commande (séparées du calcul de résultat)."""

    __tablename__ = "order_cod"
    order_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    store_id: Mapped[uuid.UUID]
    collected_amount: Mapped[Decimal | None]
    withheld_fees: Mapped[Decimal | None]
    other_withholdings: Mapped[Decimal | None]
    # Montant attendu saisi explicitement (prioritaire sur le calcul), documenté par provenance.
    expected_override: Mapped[Decimal | None]
    provenance: Mapped[dict] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, server_default=func.now()
    )

    __table_args__ = (
        ForeignKeyConstraint(
            ["order_id", "store_id"], ["orders.id", "orders.store_id"],
            name="fk_order_cod_order_store", ondelete="CASCADE",
        ),
        *_nn("collected_amount", "withheld_fees", "other_withholdings"),
    )
