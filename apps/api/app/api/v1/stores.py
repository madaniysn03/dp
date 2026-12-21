from fastapi import APIRouter, status

from app.api.deps import CurrentUser, StoreRead, UserDb
from app.schemas.stores import MembershipOut, MeOut, StoreCreate, StoreOut
from app.services import stores as svc
from app.models import WorkspaceMember
from sqlalchemy import select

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
