"""Routes publiques sans session : démonstration fictive en lecture seule et demandes d'accès pilote.

Les routes de démo réutilisent les MÊMES fonctions que l'espace connecté (mêmes calculs), avec une dépendance
d'accès qui n'autorise que l'unique boutique `is_public_demo`, en rôle lecture seule. Aucune route d'écriture.
"""

import inspect
import uuid
from collections.abc import Callable
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Path, Request, Response, status
from email_validator import EmailNotValidError, validate_email
from pydantic import Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import StoreAccess
from app.api.v1 import analytics, ops, stores
from app.core.errors import ApiError, not_found
from app.core.rate_limit import client_key, leads_limiter, public_demo_limiter
from app.db.session import get_db, set_tenant
from app.domain.enums import MemberRole
from app.models import Store
from app.schemas.common import ApiModel
from app.services import leads as lead_svc
from app.services import lifecycle

router = APIRouter(prefix="/public", tags=["public"])


def public_db(request: Request, db: Annotated[Session, Depends(get_db)]) -> Session:
    public_demo_limiter.hit(client_key(request))
    return db


PublicDb = Annotated[Session, Depends(public_db)]


def _public_store(db: Session) -> Store:
    store = db.execute(select(Store).where(Store.is_public_demo)).scalar_one_or_none()
    if store is None:
        raise ApiError(503, "DEMO_UNAVAILABLE", "La démonstration n'est pas disponible pour le moment.")
    return store


def public_access(store_id: Annotated[uuid.UUID, Path()], db: PublicDb) -> StoreAccess:
    store = _public_store(db)
    if store.id != store_id:
        raise not_found("Boutique introuvable.")
    set_tenant(db, store_id=store.id)
    return StoreAccess(user=lifecycle.SYSTEM_USER, store=store, role=MemberRole.ANALYST)


PublicRead = Annotated[StoreAccess, Depends(public_access)]


def _publicize(fn: Callable[..., Any]) -> Callable[..., Any]:
    """Même fonction de route, dépendances d'accès remplacées par l'accès public en lecture seule."""
    sig = inspect.signature(fn)
    params = [p.replace(annotation=PublicRead) if p.name == "access"
              else p.replace(annotation=PublicDb) if p.name == "db" else p for p in sig.parameters.values()]
    if "access" not in sig.parameters:
        raise TypeError(f"{fn.__name__} n'a pas de paramètre access")

    def endpoint(**kwargs: Any) -> Any:
        return fn(**kwargs)

    endpoint.__signature__ = sig.replace(parameters=params)  # type: ignore[attr-defined]
    endpoint.__name__ = f"public_{fn.__name__}"
    return endpoint


@router.get("/demo")
def demo_info(db: PublicDb, response: Response) -> dict[str, Any]:
    store = _public_store(db)
    set_tenant(db, store_id=store.id)
    response.headers["Cache-Control"] = "public, max-age=60"
    return {"store": lifecycle.public_store_out(store), "range": lifecycle.demo_range(db, store),
            "label": "Données entièrement fictives, générées pour la démonstration. Lecture seule."}


_DEMO_ROUTES: list[tuple[str, Callable[..., Any]]] = [
    ("/stores/{store_id}", stores.get_store),
    ("/stores/{store_id}/dashboard", analytics.dashboard),
    ("/stores/{store_id}/carriers", analytics.carriers),
    ("/stores/{store_id}/orders", analytics.list_orders),
    ("/stores/{store_id}/orders/{order_id}", analytics.get_order),
    ("/stores/{store_id}/products", analytics.list_products),
    ("/stores/{store_id}/products/{product_id}", analytics.get_product),
    ("/stores/{store_id}/ad-spend", ops.list_ad_spend),
    ("/stores/{store_id}/delivery/carriers", ops.delivery_carriers),
    ("/stores/{store_id}/delivery/queue", ops.delivery_queue),
    ("/stores/{store_id}/cash", ops.cash),
    ("/stores/{store_id}/settlements/{settlement_id}", ops.get_settlement),
]
for _path, _fn in _DEMO_ROUTES:
    router.add_api_route(f"/demo{_path}", _publicize(_fn), methods=["GET"])


# ── Demandes d'accès pilote ────────────────────────────────────────────────────

Volume = Literal["<100", "100-500", "500-2000", ">2000"]


def _clean(v: str | None) -> str | None:
    if v is None:
        return None
    v = " ".join(v.split())
    return v or None


class LeadIn(ApiModel):
    business_name: str = Field(min_length=2, max_length=160)
    contact_name: str = Field(min_length=2, max_length=120)
    contact_email: str = Field(max_length=254)
    store_name: str | None = Field(default=None, max_length=160)
    approximate_volume: Volume
    message: str | None = Field(default=None, max_length=1000)
    consent: bool
    website: str | None = Field(default=None, max_length=200, description="Champ piège anti-robot : doit rester vide")

    @field_validator("business_name", "contact_name", "store_name", mode="before")
    @classmethod
    def _norm(cls, v: Any) -> Any:
        return _clean(v) if isinstance(v, str) else v

    @field_validator("contact_email")
    @classmethod
    def _email(cls, v: str) -> str:
        try:
            return validate_email(v.strip(), check_deliverability=False).normalized.lower()
        except EmailNotValidError as e:
            raise ValueError("Adresse email invalide.") from e

    @field_validator("message", mode="before")
    @classmethod
    def _msg(cls, v: Any) -> Any:
        return (v.strip() or None) if isinstance(v, str) else v


@router.post("/leads", status_code=status.HTTP_201_CREATED)
def create_lead(body: LeadIn, request: Request, db: Annotated[Session, Depends(get_db)]) -> dict[str, str]:
    leads_limiter.hit(client_key(request))
    if not body.consent:
        raise ApiError(422, "CONSENT_REQUIRED", "Le consentement à être recontacté est nécessaire.",
                       [{"field": "consent", "code": "required", "message": "Cochez la case pour envoyer la demande."}])
    message = ("Demande enregistrée. Aucun email automatique n'est envoyé : "
               "l'équipe vous recontactera à l'adresse indiquée.")
    if body.website:  # robot : réponse identique, rien n'est stocké
        return {"status": "received", "message": message}
    lead_svc.create_lead(db, business_name=body.business_name, contact_name=body.contact_name,
                         contact_email=str(body.contact_email), store_name=body.store_name,
                         approximate_volume=body.approximate_volume, message=body.message)
    return {"status": "received", "message": message}
