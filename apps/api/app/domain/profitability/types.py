"""Entrées et sorties du moteur de rentabilité (fonctions pures, sans I/O)."""

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from enum import StrEnum

from app.domain.enums import OrderStatus

COST_FIELDS = ("outbound_fee", "return_fee", "packaging_fee", "commission", "other_variable_cost")


@dataclass(frozen=True)
class LineInput:
    line_id: str  # identifiant stable (départage déterministe des centimes)
    sku: str
    quantity: int
    unit_sale_price: Decimal
    line_discount: Decimal = Decimal("0")
    unit_cost_snapshot: Decimal | None = None  # None = coût unitaire inconnu
    lost_quantity: int | None = None  # unités non récupérables ; None = inconnu


@dataclass(frozen=True)
class OrderCostsInput:
    """None = inconnu ; Decimal('0') = nul confirmé / non applicable explicite."""

    outbound_fee: Decimal | None = None
    return_fee: Decimal | None = None
    packaging_fee: Decimal | None = None
    commission: Decimal | None = None
    other_variable_cost: Decimal | None = None


@dataclass(frozen=True)
class OrderInput:
    order_id: str
    status: OrderStatus
    lines: tuple[LineInput, ...]
    discount: Decimal = Decimal("0")
    shipping_charge: Decimal = Decimal("0")
    refund_amount: Decimal | None = None  # None = inconnu
    costs: OrderCostsInput = field(default_factory=OrderCostsInput)
    carrier: str | None = None
    campaign_key: str | None = None
    created_day: date | None = None  # jour local (fuseau boutique) de création — cohorte


class AdCoverageState(StrEnum):
    CONFIRMED_COMPLETE = "CONFIRMED_COMPLETE"  # dépenses de la période confirmées complètes
    CONFIRMED_NONE = "CONFIRMED_NONE"  # aucune dépense sur la période, confirmé
    UNCONFIRMED = "UNCONFIRMED"  # exhaustivité non confirmée (même si 0 importé)


@dataclass(frozen=True)
class AdSpendItem:
    spend_date: date
    amount: Decimal
    sku: str | None = None  # None = dépense non allouée à un produit
    channel: str | None = None
    campaign_key: str | None = None


@dataclass(frozen=True)
class Metric:
    """Valeur d'indicateur. value=None ⇒ « — » / « Résultat complet indisponible ».

    known_subtotal : sous-total des éléments calculables (chiffre provisoire PARTIEL).
    """

    value: Decimal | None
    complete: bool
    known_subtotal: Decimal | None = None
    reason: str | None = None


@dataclass(frozen=True)
class CostBreakdown:
    product_cost: Decimal | None
    outbound_fee: Decimal | None
    return_fee: Decimal | None
    packaging_fee: Decimal | None
    commission: Decimal | None
    other_variable_cost: Decimal | None

    def as_dict(self) -> dict[str, Decimal | None]:
        return {
            "product_cost": self.product_cost,
            "outbound_fee": self.outbound_fee,
            "return_fee": self.return_fee,
            "packaging_fee": self.packaging_fee,
            "commission": self.commission,
            "other_variable_cost": self.other_variable_cost,
        }


@dataclass(frozen=True)
class OrderResult:
    order_id: str
    status: OrderStatus
    potential_amount: Decimal
    realized_net_revenue: Decimal | None
    costs: CostBreakdown
    direct_cost: Decimal | None  # None si une composante est inconnue
    known_direct_cost: Decimal  # somme des composantes connues
    contribution_before_ads: Decimal | None
    missing: tuple[str, ...]  # champs inconnus empêchant le calcul complet
    anomalies: tuple[str, ...]  # codes d'anomalie métier

    @property
    def complete(self) -> bool:
        return self.contribution_before_ads is not None


class DomainValidationError(ValueError):
    """Donnée structurellement impossible (à rejeter à l'import, jamais à interpréter)."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
