import uuid
from datetime import date
from decimal import Decimal
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import Response
from pydantic import Field, field_validator

from app.api.deps import StoreRead, StoreWrite, UserDb
from app.core.rate_limit import exports_limiter
from app.domain.enums import AdChannel
from app.domain.reconciliation.cod import ReconciliationState
from app.schemas.common import ApiModel, MoneyIn
from app.services.analytics.period_params import resolve_period
from app.services.ops import ads as ads_svc
from app.services.ops import cash as cash_svc
from app.services.ops import delivery as delivery_svc
from app.services.ops.exports import EXPORTS

router = APIRouter(tags=["operations"])

Start = Annotated[date | None, Query()]
End = Annotated[date | None, Query()]


def _text(v: str) -> str:
    v = v.strip()
    if not v:
        raise ValueError("Champ obligatoire.")
    return v


# ── Publicité ──────────────────────────────────────────────────────────────────


@router.get("/stores/{store_id}/ad-spend")
def list_ad_spend(access: StoreRead, db: UserDb, start: Start = None, end: End = None,
                  channel: AdChannel | None = None) -> dict[str, Any]:
    return ads_svc.list_spend(db, access, resolve_period(access.store, start, end), channel)


class AdSpendIn(ApiModel):
    spend_date: date
    channel: AdChannel
    campaign_key: str = Field(min_length=1, max_length=200)
    amount: MoneyIn
    sku: str | None = Field(default=None, max_length=120)
    source_reference: str | None = Field(default=None, max_length=200)

    _c = field_validator("campaign_key")(lambda cls, v: _text(v))


@router.post("/stores/{store_id}/ad-spend", status_code=status.HTTP_201_CREATED)
def create_ad_spend(access: StoreWrite, db: UserDb, body: AdSpendIn) -> dict[str, Any]:
    return ads_svc.create_spend(db, access, body.spend_date, body.channel, body.campaign_key, Decimal(body.amount),
                                (body.sku or "").strip() or None, (body.source_reference or "").strip() or None)


class AdSpendUpdate(ApiModel):
    amount: MoneyIn


@router.patch("/stores/{store_id}/ad-spend/{spend_id}")
def update_ad_spend(access: StoreWrite, db: UserDb, spend_id: uuid.UUID, body: AdSpendUpdate) -> dict[str, Any]:
    return ads_svc.update_spend(db, access, spend_id, Decimal(body.amount))


@router.delete("/stores/{store_id}/ad-spend/{spend_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_ad_spend(access: StoreWrite, db: UserDb, spend_id: uuid.UUID) -> None:
    ads_svc.delete_spend(db, access, spend_id)


# ── Livraison ──────────────────────────────────────────────────────────────────


@router.get("/stores/{store_id}/delivery/carriers")
def delivery_carriers(access: StoreRead, db: UserDb, start: Start = None, end: End = None) -> dict[str, Any]:
    return delivery_svc.carriers_report(db, access, resolve_period(access.store, start, end))


@router.get("/stores/{store_id}/delivery/queue")
def delivery_queue(access: StoreRead, db: UserDb, start: Start = None, end: End = None,
                   reason: Literal[delivery_svc.QUEUE_REASONS] | None = None) -> dict[str, Any]:  # type: ignore[valid-type]
    return delivery_svc.resolution_queue(db, access, resolve_period(access.store, start, end), reason)


# ── Trésorerie ─────────────────────────────────────────────────────────────────


@router.get("/stores/{store_id}/cash")
def cash(access: StoreRead, db: UserDb, start: Start = None, end: End = None,
         state: ReconciliationState | None = None) -> dict[str, Any]:
    return cash_svc.cash_overview(db, access, resolve_period(access.store, start, end),
                                  state.value if state else None)


class SettlementIn(ApiModel):
    carrier: str = Field(min_length=1, max_length=120)
    external_reference: str = Field(min_length=1, max_length=120)
    received_at: date
    received_amount: MoneyIn
    note: str | None = Field(default=None, max_length=500)

    _c = field_validator("carrier", "external_reference")(lambda cls, v: _text(v))


@router.post("/stores/{store_id}/settlements", status_code=status.HTTP_201_CREATED)
def create_settlement(access: StoreWrite, db: UserDb, body: SettlementIn) -> dict[str, Any]:
    return cash_svc.create_settlement(db, access, body.carrier, body.external_reference, body.received_at,
                                      Decimal(body.received_amount), body.note)


@router.get("/stores/{store_id}/settlements/{settlement_id}")
def get_settlement(access: StoreRead, db: UserDb, settlement_id: uuid.UUID) -> dict[str, Any]:
    return cash_svc.settlement_detail(db, access, settlement_id)


class AllocationIn(ApiModel):
    order: str = Field(min_length=1, max_length=120, description="ID interne ou identifiant de commande source")
    amount: Decimal = Field(max_digits=16, decimal_places=2)
    is_correction: bool = False
    note: str | None = Field(default=None, max_length=500)


@router.post("/stores/{store_id}/settlements/{settlement_id}/allocations", status_code=status.HTTP_201_CREATED)
def add_allocation(access: StoreWrite, db: UserDb, settlement_id: uuid.UUID, body: AllocationIn) -> dict[str, Any]:
    return cash_svc.add_allocation(db, access, settlement_id, body.order, body.amount, body.is_correction,
                                   (body.note or "").strip() or None)


# ── Exports ────────────────────────────────────────────────────────────────────


def _limit_exports(access: StoreRead) -> None:
    exports_limiter.hit(str(access.user.id))


ExportQuota = Annotated[None, Depends(_limit_exports)]


@router.get("/stores/{store_id}/exports/{kind}.csv")
def export_csv(access: StoreRead, _q: ExportQuota, db: UserDb, kind: Literal["orders", "products", "cash", "settlements", "ad-spend"],
               start: Start = None, end: End = None) -> Response:
    period = resolve_period(access.store, start, end)
    body = EXPORTS[kind](db, access, period)
    name = f"{kind}-{period.start.isoformat()}_{period.end.isoformat()}.csv"
    return Response(body, media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"})
