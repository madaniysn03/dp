import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.core.logging import request_id_var
from app.core.security import AuthUser
from app.db.session import set_tenant
from app.domain.enums import MemberRole
from app.models import AuditEvent, Store, Workspace, WorkspaceMember
from app.schemas.stores import StoreCreate, StoreOut, StoreSettings, StoreUpdate


def list_user_stores(db: Session, user: AuthUser) -> list[StoreOut]:
    rows = db.execute(
        select(Store, WorkspaceMember.role)
        .join(WorkspaceMember, WorkspaceMember.workspace_id == Store.workspace_id)
        .where(WorkspaceMember.auth_user_id == user.id)
        .order_by(Store.created_at)
    ).all()
    return [to_out(store, role) for store, role in rows]


def to_out(store: Store, role: str | None) -> StoreOut:
    return StoreOut(
        id=store.id, workspace_id=store.workspace_id, name=store.name, currency=store.currency,
        timezone=store.timezone, settings=StoreSettings.model_validate(store.settings or {}),
        is_demo=store.is_demo, created_at=store.created_at, role=role,
    )


def create_store(db: Session, user: AuthUser, data: StoreCreate, *, is_demo: bool = False) -> StoreOut:
    """Crée espace + appartenance OWNER + boutique dans la même transaction.

    MVP : une seule boutique réelle et une boutique démo privée au maximum par utilisateur.
    """
    existing = list_user_stores(db, user)
    if any(s.is_demo == is_demo for s in existing):
        kind = "de démonstration" if is_demo else "réelle"
        raise ApiError(409, "STORE_LIMIT", f"Vous avez déjà une boutique {kind}. Le MVP en autorise une seule.")

    workspace = Workspace(id=uuid.uuid4(), name=data.name)
    db.add(workspace)
    db.flush()
    db.add(WorkspaceMember(workspace_id=workspace.id, auth_user_id=user.id, role=MemberRole.OWNER.value))
    db.flush()
    store = Store(
        id=uuid.uuid4(), workspace_id=workspace.id, name=data.name, currency=data.currency,
        timezone=data.timezone, settings=data.settings.model_dump(mode="json"), is_demo=is_demo,
    )
    db.add(store)
    db.flush()
    set_tenant(db, store_id=store.id)
    db.add(AuditEvent(
        store_id=store.id, actor_id=user.id, action="store.created", entity_type="store",
        entity_id=store.id, changed_fields={"is_demo": is_demo}, request_id=request_id_var.get(),
    ))
    db.flush()
    return to_out(store, MemberRole.OWNER.value)


def update_store(db: Session, user: AuthUser, store: Store, role: str, data: StoreUpdate) -> StoreOut:
    """Les tarifs par défaut ne modifient jamais les commandes existantes (valeurs figées à la création)."""
    changed: dict = {}
    if data.name is not None and data.name != store.name:
        changed["name"] = {"from": store.name, "to": data.name}
        store.name = data.name
    if data.settings is not None:
        new = data.settings.model_dump(mode="json")
        old = StoreSettings.model_validate(store.settings or {}).model_dump(mode="json")
        diff = {k: {"from": old.get(k), "to": v} for k, v in new.items() if old.get(k) != v}
        if diff:
            changed["settings"] = diff
            store.settings = new
    if changed:
        db.add(AuditEvent(store_id=store.id, actor_id=user.id, action="store.updated", entity_type="store",
                          entity_id=store.id, changed_fields=changed, request_id=request_id_var.get()))
        db.flush()
    return to_out(store, role)
