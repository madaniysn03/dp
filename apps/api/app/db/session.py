"""Sessions SQLAlchemy et contexte tenant pour la RLS PostgreSQL.

L'API se connecte avec le rôle applicatif minimal (cod_app), soumis à la RLS.
Au début de CHAQUE transaction, les variables transactionnelles app.user_id et
app.store_id sont positionnées depuis session.info["tenant"] (événement after_begin) :
elles survivent donc à un commit intermédiaire et ne fuient jamais d'une requête à l'autre
(set_config(..., true) = portée transaction, compatible pool de connexions).
"""

import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from functools import lru_cache

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings


@dataclass
class TenantContext:
    user_id: uuid.UUID | None = None
    store_id: uuid.UUID | None = None


@lru_cache
def get_engine() -> Engine:
    s = get_settings()
    return create_engine(s.database_url, pool_pre_ping=True, pool_size=5, max_overflow=10)


@lru_cache
def get_sessionmaker() -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(), expire_on_commit=False, autoflush=False)


@event.listens_for(Session, "after_begin")
def _apply_tenant_context(session: Session, _transaction, connection) -> None:  # type: ignore[no-untyped-def]
    ctx: TenantContext | None = session.info.get("tenant")
    user_id = str(ctx.user_id) if ctx and ctx.user_id else ""
    store_id = str(ctx.store_id) if ctx and ctx.store_id else ""
    connection.exec_driver_sql(
        "SELECT set_config('app.user_id', %s, true), set_config('app.store_id', %s, true)",
        (user_id, store_id),
    )


def set_tenant(session: Session, *, user_id: uuid.UUID | None = None, store_id: uuid.UUID | None = None) -> None:
    """Change le contexte tenant, y compris dans la transaction déjà ouverte."""
    ctx: TenantContext = session.info.setdefault("tenant", TenantContext())
    if user_id is not None:
        ctx.user_id = user_id
    if store_id is not None:
        ctx.store_id = store_id
    if session.in_transaction():
        session.connection().exec_driver_sql(
            "SELECT set_config('app.user_id', %s, true), set_config('app.store_id', %s, true)",
            (str(ctx.user_id or ""), str(ctx.store_id or "")),
        )


def get_db() -> Iterator[Session]:
    session = get_sessionmaker()()
    session.info["tenant"] = TenantContext()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
