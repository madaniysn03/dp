"""Cycle de vie des boutiques : espace de démonstration privé, remise à zéro, suppression, démo publique."""

import uuid
from dataclasses import dataclass
from datetime import date
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.core.logging import request_id_var
from app.core.security import AuthUser
from app.db.session import set_tenant
from app.domain.enums import MemberRole
from app.models import AuditEvent, Order, Store, Workspace
from app.schemas.stores import StoreCreate, StoreOut
from app.services import stores as store_svc
from app.services.demo import loader

DEMO_NAME = "Boutique de démonstration (fictive)"
PUBLIC_DEMO_NAME = "Boutique démo publique (fictive)"
SYSTEM_USER = AuthUser(id=uuid.UUID(int=0), email=None)


@dataclass(frozen=True)
class _Access:
    user: AuthUser
    store: Store

    @property
    def store_id(self) -> uuid.UUID:
        return self.store.id


def _audit(db: Session, store: Store, user: AuthUser, action: str, fields: dict[str, Any]) -> None:
    db.add(AuditEvent(store_id=store.id, actor_id=user.id, action=action, entity_type="store", entity_id=store.id,
                      changed_fields=fields, request_id=request_id_var.get()))


def create_demo_store(db: Session, user: AuthUser) -> dict[str, Any]:
    """Espace démo isolé : espace de travail et boutique distincts de la boutique réelle."""
    out = store_svc.create_store(db, user, StoreCreate(name=DEMO_NAME), is_demo=True)
    store = db.get(Store, out.id)
    assert store is not None
    loaded = loader.load(db, _Access(user, store))
    db.flush()
    return {"store": store_svc.to_out(store, MemberRole.OWNER.value), "loaded": loaded}


def reset_demo_store(db: Session, user: AuthUser, store: Store) -> dict[str, Any]:
    if not store.is_demo or store.is_public_demo:
        raise ApiError(409, "NOT_DEMO", "Seule une boutique de démonstration peut être remise à zéro.")
    access = _Access(user, store)
    loader.purge(db, access, keep_audit=False)
    loaded = loader.load(db, access)
    _audit(db, store, user, "demo.reset", {"start": loaded["start"], "end": loaded["end"]})
    db.flush()
    return {"store": store_svc.to_out(store, MemberRole.OWNER.value), "loaded": loaded}


def delete_store(db: Session, user: AuthUser, store: Store, confirm_name: str) -> None:
    """Suppression définitive et transactionnelle : données métier, audit, boutique, espace et appartenances.

    Les fichiers bruts d'import ne sont jamais conservés (supprimés après aperçu), il n'y a donc aucun fichier à
    effacer. Les identifiants techniques ne sont pas réutilisés.
    """
    if confirm_name.strip() != store.name:
        raise ApiError(422, "CONFIRMATION_MISMATCH", "Le nom saisi ne correspond pas au nom de la boutique.",
                       [{"field": "confirm_name", "code": "mismatch", "message": "Saisissez exactement le nom de la boutique."}])
    access = _Access(user, store)
    loader.purge(db, access, keep_audit=False)
    workspace_id = store.workspace_id
    db.execute(delete(Store).where(Store.id == store.id))
    # L'espace ne contient qu'une boutique (MVP) : il est supprimé avec ses appartenances (cascade).
    remaining = db.execute(select(func.count()).select_from(Store).where(Store.workspace_id == workspace_id)).scalar_one()
    if remaining == 0:
        db.execute(delete(Workspace).where(Workspace.id == workspace_id))
    db.flush()


# ── Démo publique (exploitant, rôle propriétaire de la base) ──────────────────


def seed_public_demo(db: Session, anchor: date | None = None) -> dict[str, Any]:
    """Crée ou recharge l'unique boutique de démonstration publique. À exécuter avec DATABASE_OWNER_URL."""
    store = db.execute(select(Store).where(Store.is_public_demo)).scalar_one_or_none()
    if store is None:
        ws = Workspace(id=uuid.uuid4(), name=PUBLIC_DEMO_NAME)
        db.add(ws)
        db.flush()
        store = Store(id=uuid.uuid4(), workspace_id=ws.id, name=PUBLIC_DEMO_NAME, is_demo=True, is_public_demo=True,
                      settings={})
        db.add(store)
        db.flush()
    set_tenant(db, user_id=SYSTEM_USER.id, store_id=store.id)
    access = _Access(SYSTEM_USER, store)
    loader.purge(db, access, keep_audit=False)
    loaded = loader.load(db, access, anchor)
    db.flush()
    return {"store_id": str(store.id), **loaded}


def demo_range(db: Session, store: Store) -> dict[str, str | None]:
    lo, hi = db.execute(select(func.min(Order.created_at_source), func.max(Order.created_at_source))
                        .where(Order.store_id == store.id)).one()
    tz = ZoneInfo(store.timezone)
    return {"start": lo.astimezone(tz).date().isoformat() if lo else None,
            "end": hi.astimezone(tz).date().isoformat() if hi else None}


def public_store_out(store: Store) -> StoreOut:
    return store_svc.to_out(store, MemberRole.ANALYST.value)
