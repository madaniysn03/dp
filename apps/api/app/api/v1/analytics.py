import uuid
from datetime import date
from decimal import Decimal
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Query, status
from pydantic import Field, model_validator
from sqlalchemy import select

from app.api.deps import StoreRead, StoreWrite, UserDb
from app.domain.enums import AdCoverageStatus, OrderStatus
from app.models import Carrier
from app.schemas.common import ApiModel, MoneyIn
from app.schemas.stores import StoreOut, StoreUpdate
from app.services import stores as store_svc
from app.services.analytics import coverage as coverage_svc
from app.services.analytics import dashboard as dash_svc
from app.services.analytics import defaults as defaults_svc
from app.services.analytics import orders as order_svc
from app.services.analytics import products as product_svc
from app.services.analytics.loader import OrderFilters
from app.services.analytics.period_params import resolve_period

router = APIRouter(tags=["analytics"])

Start = Annotated[date | None, Query(description="Début inclusif (AAAA-MM-JJ, fuseau boutique)")]
End = Annotated[date | None, Query(description="Fin inclusive")]


def _filters(status_: list[OrderStatus] | None, carrier: list[uuid.UUID] | None, q: str | None,
             product: uuid.UUID | None = None) -> OrderFilters:
    return OrderFilters(statuses=tuple(s.value for s in status_ or []), carrier_ids=tuple(carrier or []),
                        search=(q or "").strip()[:120] or None, product_id=product)


@router.patch("/stores/{store_id}", response_model=StoreOut)
def update_store(access: StoreWrite, db: UserDb, data: StoreUpdate) -> StoreOut:
    return store_svc.update_store(db, access.user, access.store, access.role.value, data)


@router.get("/stores/{store_id}/dashboard")
def dashboard(access: StoreRead, db: UserDb, start: Start = None, end: End = None,
              status_: Annotated[list[OrderStatus] | None, Query(alias="status")] = None,
              carrier: Annotated[list[uuid.UUID] | None, Query()] = None,
              compare: bool = True) -> dict[str, Any]:
    period = resolve_period(access.store, start, end)
    return dash_svc.dashboard(db, access.store, period, _filters(status_, carrier, None), compare)


@router.get("/stores/{store_id}/carriers")
def carriers(access: StoreRead, db: UserDb) -> list[dict[str, str]]:
    rows = db.execute(select(Carrier).where(Carrier.store_id == access.store_id).order_by(Carrier.name)).scalars()
    return [{"id": str(c.id), "name": c.name} for c in rows]


@router.get("/stores/{store_id}/orders")
def list_orders(access: StoreRead, db: UserDb, start: Start = None, end: End = None,
                status_: Annotated[list[OrderStatus] | None, Query(alias="status")] = None,
                carrier: Annotated[list[uuid.UUID] | None, Query()] = None,
                product: uuid.UUID | None = None,
                q: Annotated[str | None, Query(max_length=120)] = None,
                incomplete: bool = False,
                sort: Literal["created_desc", "created_asc", "contribution_asc", "contribution_desc"] = "created_desc",
                page: Annotated[int, Query(ge=1, le=10_000)] = 1,
                page_size: Annotated[int, Query(ge=1, le=200)] = 50) -> dict[str, Any]:
    period = resolve_period(access.store, start, end)
    return order_svc.list_orders(db, access, period, _filters(status_, carrier, q, product),
                                 incomplete_only=incomplete, sort=sort, page=page, page_size=page_size)


@router.get("/stores/{store_id}/orders/{order_id}")
def get_order(access: StoreRead, db: UserDb, order_id: uuid.UUID) -> dict[str, Any]:
    return order_svc.order_detail(db, access, order_id)


CostField = Literal["outbound_fee", "return_fee", "packaging_fee", "commission", "other_variable_cost"]


class LineCorrection(ApiModel):
    line_id: str = Field(min_length=1, max_length=120)
    lost_quantity: int | None = Field(ge=0)


class OrderCorrection(ApiModel):
    """Champ absent = inchangé ; champ présent à null = valeur inconnue (jamais 0 implicite)."""

    refund_amount: MoneyIn | None = None
    costs: dict[CostField, MoneyIn | None] = Field(default_factory=dict)
    lines: list[LineCorrection] = Field(default_factory=list, max_length=200)
    reason: str | None = Field(default=None, max_length=500)


@router.patch("/stores/{store_id}/orders/{order_id}")
def correct_order(access: StoreWrite, db: UserDb, order_id: uuid.UUID, body: OrderCorrection) -> dict[str, Any]:
    changes = {"refund_amount": body.refund_amount} if "refund_amount" in body.model_fields_set else {}
    return order_svc.update_order(db, access, order_id, changes, dict(body.costs),
                                  {l.line_id: l.lost_quantity for l in body.lines}, body.reason)


@router.get("/stores/{store_id}/products")
def list_products(access: StoreRead, db: UserDb, start: Start = None, end: End = None) -> dict[str, Any]:
    return product_svc.list_products(db, access, resolve_period(access.store, start, end))


@router.get("/stores/{store_id}/products/{product_id}")
def get_product(access: StoreRead, db: UserDb, product_id: uuid.UUID, start: Start = None,
                end: End = None) -> dict[str, Any]:
    return product_svc.product_detail(db, access, product_id, resolve_period(access.store, start, end))


class ProductUpdate(ApiModel):
    name: str | None = Field(default=None, max_length=200)
    variant: str | None = Field(default=None, max_length=120)
    current_unit_cost: MoneyIn | None = None
    active: bool | None = None
    reason: str | None = Field(default=None, max_length=500)


@router.patch("/stores/{store_id}/products/{product_id}")
def update_product(access: StoreWrite, db: UserDb, product_id: uuid.UUID, body: ProductUpdate) -> dict[str, Any]:
    changes = {k: getattr(body, k) for k in body.model_fields_set if k != "reason"}
    if "active" in changes and changes["active"] is None:
        changes.pop("active")
    return product_svc.update_product(db, access, product_id, changes, body.reason)


class ApplyCost(ApiModel):
    unit_cost: MoneyIn
    scope: Literal["MISSING_ONLY", "ALL"] = "MISSING_ONLY"
    start: date | None = None
    end: date | None = None

    @model_validator(mode="after")
    def _period(self) -> "ApplyCost":
        if (self.start is None) != (self.end is None):
            raise ValueError("Indiquez les deux dates ou aucune.")
        if self.start and self.end and self.end < self.start:
            raise ValueError("La date de fin précède la date de début.")
        return self


class ApplyCostConfirm(ApplyCost):
    fingerprint: str = Field(min_length=8, max_length=64)


@router.post("/stores/{store_id}/products/{product_id}/apply-cost/preview")
def apply_cost_preview(access: StoreWrite, db: UserDb, product_id: uuid.UUID, body: ApplyCost) -> dict[str, Any]:
    return product_svc.apply_cost_preview(db, access, product_id, Decimal(body.unit_cost), body.scope,
                                          body.start, body.end)


@router.post("/stores/{store_id}/products/{product_id}/apply-cost/confirm")
def apply_cost_confirm(access: StoreWrite, db: UserDb, product_id: uuid.UUID,
                       body: ApplyCostConfirm) -> dict[str, Any]:
    return product_svc.apply_cost_confirm(db, access, product_id, Decimal(body.unit_cost), body.scope,
                                          body.start, body.end, body.fingerprint)


class CoverageIn(ApiModel):
    start: date
    end: date
    status: AdCoverageStatus


@router.post("/stores/{store_id}/ad-coverage", status_code=status.HTTP_201_CREATED)
def confirm_coverage(access: StoreWrite, db: UserDb, body: CoverageIn) -> dict[str, Any]:
    return coverage_svc.confirm(db, access, body.start, body.end, body.status)


@router.post("/stores/{store_id}/ad-coverage/{coverage_id}/invalidate", status_code=status.HTTP_204_NO_CONTENT)
def invalidate_coverage(access: StoreWrite, db: UserDb, coverage_id: uuid.UUID) -> None:
    coverage_svc.invalidate(db, access, coverage_id)


class DefaultsConfirm(ApiModel):
    fingerprint: str = Field(min_length=8, max_length=64)


@router.post("/stores/{store_id}/apply-defaults/preview")
def apply_defaults_preview(access: StoreWrite, db: UserDb) -> dict[str, Any]:
    return defaults_svc.preview(db, access)


@router.post("/stores/{store_id}/apply-defaults/confirm")
def apply_defaults_confirm(access: StoreWrite, db: UserDb, body: DefaultsConfirm) -> dict[str, Any]:
    return defaults_svc.confirm(db, access, body.fingerprint)
