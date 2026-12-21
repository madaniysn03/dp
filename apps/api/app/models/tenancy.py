import uuid
from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, String, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.domain.enums import MemberRole
from app.models.base import Base, Timestamps, UUIDPk, enum_check, utcnow


class Workspace(UUIDPk, Base):
    __tablename__ = "workspaces"
    name: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, server_default=func.now())


class WorkspaceMember(UUIDPk, Base):
    __tablename__ = "workspace_members"
    workspace_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"))
    auth_user_id: Mapped[uuid.UUID]
    role: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, server_default=func.now())

    __table_args__ = (
        UniqueConstraint("workspace_id", "auth_user_id"),
        CheckConstraint(enum_check("role", MemberRole), name="role"),
        Index("ix_workspace_members_auth_user_id", "auth_user_id"),
    )


class Store(UUIDPk, Timestamps, Base):
    __tablename__ = "stores"
    workspace_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(120))
    currency: Mapped[str] = mapped_column(String(3), default="MAD", server_default="MAD")
    timezone: Mapped[str] = mapped_column(String(64), default="Africa/Casablanca", server_default="Africa/Casablanca")
    # Paramètres validés par schéma Pydantic (app/schemas/stores.py) avant écriture.
    settings: Mapped[dict] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    # Unique boutique de démonstration publique (lecture seule, sans session).
    is_public_demo: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))

    __table_args__ = (
        CheckConstraint("currency = 'MAD'", name="currency_mad"),
        CheckConstraint("NOT is_public_demo OR is_demo", name="public_demo_is_demo"),
        Index("uq_stores_single_public_demo", "is_public_demo", unique=True, postgresql_where=text("is_public_demo")),
        Index("ix_stores_workspace_id", "workspace_id"),
    )
