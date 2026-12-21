import uuid
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk


class Product(UUIDPk, Timestamps, Base):
    __tablename__ = "products"
    store_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("stores.id", ondelete="CASCADE"))
    sku: Mapped[str] = mapped_column(String(120))
    name: Mapped[str | None] = mapped_column(String(200))
    variant: Mapped[str | None] = mapped_column(String(120))
    # NULL = coût inconnu ; 0 = coût connu égal à zéro.
    current_unit_cost: Mapped[Decimal | None]
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))

    __table_args__ = (
        UniqueConstraint("store_id", "sku"),
        UniqueConstraint("id", "store_id", name="uq_products_id_store"),
        CheckConstraint("current_unit_cost IS NULL OR current_unit_cost >= 0", name="cost_non_negative"),
        CheckConstraint("length(trim(sku)) > 0", name="sku_not_blank"),
    )


class Carrier(UUIDPk, Timestamps, Base):
    __tablename__ = "carriers"
    store_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("stores.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(120))
    currency: Mapped[str] = mapped_column(String(3), default="MAD", server_default="MAD")
    # Tarifs par défaut facultatifs : NULL = non renseigné (le coût reste inconnu).
    default_outbound_fee: Mapped[Decimal | None]
    default_return_fee: Mapped[Decimal | None]

    __table_args__ = (
        UniqueConstraint("store_id", "name"),
        UniqueConstraint("id", "store_id", name="uq_carriers_id_store"),
        CheckConstraint("currency = 'MAD'", name="currency_mad"),
        CheckConstraint("default_outbound_fee IS NULL OR default_outbound_fee >= 0", name="outbound_non_negative"),
        CheckConstraint("default_return_fee IS NULL OR default_return_fee >= 0", name="return_non_negative"),
    )
