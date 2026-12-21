import uuid
from datetime import datetime
from zoneinfo import available_timezones

from pydantic import Field, field_validator

from app.schemas.common import ApiModel, MoneyIn


class StoreSettings(ApiModel):
    """Paramètres de boutique. Un tarif par défaut absent (None) laisse le coût INCONNU, pas à zéro."""

    default_outbound_fee: MoneyIn | None = None
    default_return_fee: MoneyIn | None = None
    default_packaging_fee: MoneyIn | None = None
    default_commission: MoneyIn | None = None
    default_other_variable_cost: MoneyIn | None = None
    stale_shipment_days: int = Field(default=10, ge=1, le=90)
    # Choix explicite : un remboursement vide sur une commande LIVRÉE vaut 0 (sinon il reste inconnu).
    assume_no_refund_when_blank: bool = False


class StoreCreate(ApiModel):
    name: str = Field(min_length=1, max_length=120)
    timezone: str = "Africa/Casablanca"
    currency: str = "MAD"
    settings: StoreSettings = StoreSettings()

    @field_validator("name")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Le nom est obligatoire.")
        return v

    @field_validator("timezone")
    @classmethod
    def _tz(cls, v: str) -> str:
        if v not in available_timezones():
            raise ValueError("Fuseau horaire inconnu.")
        return v

    @field_validator("currency")
    @classmethod
    def _mad(cls, v: str) -> str:
        if v != "MAD":
            raise ValueError("Seule la devise MAD est prise en charge.")
        return v


class StoreUpdate(ApiModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    settings: StoreSettings | None = None

    @field_validator("name")
    @classmethod
    def _strip(cls, v: str | None) -> str | None:
        if v is None:
            return v
        v = v.strip()
        if not v:
            raise ValueError("Le nom est obligatoire.")
        return v


class StoreOut(ApiModel):
    id: uuid.UUID
    workspace_id: uuid.UUID
    name: str
    currency: str
    timezone: str
    settings: StoreSettings
    is_demo: bool
    created_at: datetime
    role: str | None = None


class MembershipOut(ApiModel):
    workspace_id: uuid.UUID
    role: str


class MeOut(ApiModel):
    user_id: uuid.UUID
    email: str | None
    memberships: list[MembershipOut]
    stores: list[StoreOut]
