from fastapi import APIRouter, status
from pydantic import Field
from sqlalchemy import select

from app.api.deps import CurrentUser, StoreOwner, StoreRead, UserDb
from app.models import WorkspaceMember
from app.schemas.common import ApiModel
from app.schemas.stores import MembershipOut, MeOut, StoreCreate, StoreOut
from app.services import lifecycle
from app.services import stores as svc

router = APIRouter(tags=["stores"])


@router.get("/me", response_model=MeOut)
def me(user: CurrentUser, db: UserDb) -> MeOut:
    memberships = db.execute(
        select(WorkspaceMember.workspace_id, WorkspaceMember.role).where(WorkspaceMember.auth_user_id == user.id)
    ).all()
    return MeOut(
        user_id=user.id, email=user.email,
        memberships=[MembershipOut(workspace_id=w, role=r) for w, r in memberships],
        stores=svc.list_user_stores(db, user),
    )


@router.get("/stores", response_model=list[StoreOut])
def list_stores(user: CurrentUser, db: UserDb) -> list[StoreOut]:
    return svc.list_user_stores(db, user)


@router.post("/stores", response_model=StoreOut, status_code=status.HTTP_201_CREATED)
def create_store(data: StoreCreate, user: CurrentUser, db: UserDb) -> StoreOut:
    return svc.create_store(db, user, data)


@router.get("/stores/{store_id}", response_model=StoreOut)
def get_store(access: StoreRead) -> StoreOut:
    return svc.to_out(access.store, access.role.value)


# ── Cycle de vie : démo privée, remise à zéro, suppression ────────────────────



@router.post("/demo-store", status_code=status.HTTP_201_CREATED)
def create_demo_store(user: CurrentUser, db: UserDb) -> dict:
    """Crée l'espace de démonstration privé (fictif, isolé de la boutique réelle) et charge le jeu fictif."""
    return lifecycle.create_demo_store(db, user)


@router.post("/stores/{store_id}/demo/reset")
def reset_demo_store(access: StoreOwner, db: UserDb) -> dict:
    return lifecycle.reset_demo_store(db, access.user, access.store)


class StoreDelete(ApiModel):
    confirm_name: str = Field(min_length=1, max_length=120)


@router.delete("/stores/{store_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_store(access: StoreOwner, db: UserDb, body: StoreDelete) -> None:
    lifecycle.delete_store(db, access.user, access.store, body.confirm_name)
