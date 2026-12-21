"""Dépendances d'accès : utilisateur authentifié, puis boutique autorisée.

Toute route privée qui manipule une boutique dépend de `store_access` : l'appartenance
est vérifiée par une requête SQL explicite (filtre membre) ET par la RLS. Un identifiant
de boutique d'un autre espace renvoie 404, sans révéler son existence.
"""

import uuid
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Path
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiError, not_found
from app.core.security import AuthUser, decode_access_token
from app.db.session import get_db, set_tenant
from app.domain.enums import MemberRole
from app.models import Store, WorkspaceMember

_bearer = HTTPBearer(auto_error=False)


def current_user(creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]) -> AuthUser:
    if creds is None or creds.scheme.lower() != "bearer" or not creds.credentials:
        raise ApiError(401, "UNAUTHENTICATED", "Authentification requise.")
    return decode_access_token(creds.credentials)


def user_db(user: Annotated[AuthUser, Depends(current_user)], db: Annotated[Session, Depends(get_db)]) -> Session:
    set_tenant(db, user_id=user.id)
    return db


@dataclass(frozen=True)
class StoreAccess:
    user: AuthUser
    store: Store
    role: MemberRole

    @property
    def store_id(self) -> uuid.UUID:
        return self.store.id

    @property
    def can_write(self) -> bool:
        return self.role in (MemberRole.OWNER, MemberRole.MEMBER) and not self.store.is_public_demo

    @property
    def is_owner(self) -> bool:
        return self.role == MemberRole.OWNER


def store_access(
    store_id: Annotated[uuid.UUID, Path()],
    user: Annotated[AuthUser, Depends(current_user)],
    db: Annotated[Session, Depends(user_db)],
) -> StoreAccess:
    row = db.execute(
        select(Store, WorkspaceMember.role)
        .join(WorkspaceMember, WorkspaceMember.workspace_id == Store.workspace_id)
        .where(Store.id == store_id, WorkspaceMember.auth_user_id == user.id)
    ).first()
    if row is None:
        raise not_found("Boutique introuvable.")
    set_tenant(db, store_id=store_id)
    return StoreAccess(user=user, store=row[0], role=MemberRole(row[1]))


def writable_store(access: Annotated[StoreAccess, Depends(store_access)]) -> StoreAccess:
    if not access.can_write:
        raise ApiError(403, "FORBIDDEN", "Votre rôle ne permet pas de modifier cette boutique.")
    return access


def owner_store(access: Annotated[StoreAccess, Depends(store_access)]) -> StoreAccess:
    if not access.is_owner or access.store.is_public_demo:
        raise ApiError(403, "FORBIDDEN", "Action réservée au propriétaire de la boutique.")
    return access


CurrentUser = Annotated[AuthUser, Depends(current_user)]
UserDb = Annotated[Session, Depends(user_db)]
StoreRead = Annotated[StoreAccess, Depends(store_access)]
StoreWrite = Annotated[StoreAccess, Depends(writable_store)]
StoreOwner = Annotated[StoreAccess, Depends(owner_store)]
