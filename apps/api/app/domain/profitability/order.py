"""Calcul par commande : CA potentiel, CA réalisé, coûts consommés, contribution (CDC §6.2–6.4).

Applicabilité des frais par statut (convention documentée dans docs/business-rules.md) :
un frais sans valeur (None) sur un statut où il ne peut pas avoir été engagé vaut 0
« non applicable par statut » ; sur un statut où il peut avoir été engagé, il reste INCONNU.
Une valeur renseignée est toujours prise en compte, quel que soit le statut.
"""

from decimal import Decimal

from app.domain.enums import OrderStatus as S
from app.domain.money import ZERO, add, money, mul, sub, sum_known
from app.domain.profitability.types import (
    COST_FIELDS,
    CostBreakdown,
    DomainValidationError,
    LineInput,
    OrderInput,
    OrderResult,
)

SHIPPED_OR_LATER = frozenset({S.SHIPPED, S.DELIVERED, S.REFUSED, S.RETURNED})
CLOSED_AFTER_DELIVERY = frozenset({S.DELIVERED, S.RETURNED})

# Statuts pour lesquels chaque frais PEUT avoir été engagé (sinon None → 0 non applicable).
APPLICABLE: dict[str, frozenset[S]] = {
    "outbound_fee": SHIPPED_OR_LATER,
    "return_fee": frozenset({S.REFUSED, S.RETURNED}),
    "packaging_fee": SHIPPED_OR_LATER,
    "commission": CLOSED_AFTER_DELIVERY,
    "other_variable_cost": SHIPPED_OR_LATER,
}
# Statut UNKNOWN : rien n'est présumé non applicable.
for _f in COST_FIELDS:
    APPLICABLE[_f] = APPLICABLE[_f] | {S.UNKNOWN}


def line_gross(line: LineInput) -> Decimal:
    return money(line.unit_sale_price * line.quantity)


def line_net(line: LineInput) -> Decimal:
    return money(line_gross(line) - line.line_discount)


def validate_order(order: OrderInput) -> None:
    if not order.lines:
        raise DomainValidationError("NO_LINES", "Commande sans ligne.")
    seen: set[str] = set()
    for line in order.lines:
        if line.line_id in seen:
            raise DomainValidationError("DUPLICATE_LINE", "Identifiant de ligne en double.")
        seen.add(line.line_id)
        if line.quantity <= 0:
            raise DomainValidationError("INVALID_QUANTITY", "La quantité doit être strictement positive.")
        if line.unit_sale_price < 0 or line.line_discount < 0:
            raise DomainValidationError("INVALID_MONEY", "Prix et remises doivent être positifs ou nuls.")
        if line.line_discount > line_gross(line):
            raise DomainValidationError("INVALID_MONEY", "Remise de ligne supérieure au montant de la ligne.")
        if line.unit_cost_snapshot is not None and line.unit_cost_snapshot < 0:
            raise DomainValidationError("INVALID_MONEY", "Coût unitaire négatif.")
        if line.lost_quantity is not None and not 0 <= line.lost_quantity <= line.quantity:
            raise DomainValidationError("PARTIAL_FULFILLMENT_UNSUPPORTED",
                                        "Quantité perdue hors bornes (0 ≤ perdue ≤ quantité).")
    for name in ("discount", "shipping_charge"):
        if getattr(order, name) < 0:
            raise DomainValidationError("INVALID_MONEY", f"{name} négatif.")
    if order.refund_amount is not None and order.refund_amount < 0:
        raise DomainValidationError("INVALID_MONEY", "Remboursement négatif.")
    for f in COST_FIELDS:
        v = getattr(order.costs, f)
        if v is not None and v < 0:
            raise DomainValidationError("INVALID_MONEY", f"{f} négatif.")
    if potential_amount(order) < 0:
        raise DomainValidationError("INVALID_MONEY", "Remise de commande supérieure au montant dû.")


def potential_amount(order: OrderInput) -> Decimal:
    """Σ(net des lignes) − remise commande + livraison facturée au client."""
    return money(sum((line_net(l) for l in order.lines), ZERO) - order.discount + order.shipping_charge)


def realized_net_revenue(order: OrderInput, potential: Decimal) -> tuple[Decimal | None, list[str], list[str]]:
    missing: list[str] = []
    anomalies: list[str] = []
    if order.status == S.UNKNOWN:
        anomalies.append("UNKNOWN_STATUS")
        return None, ["status"], anomalies
    if order.status not in CLOSED_AFTER_DELIVERY:
        return ZERO, missing, anomalies
    if order.refund_amount is None:
        return None, ["refund_amount"], anomalies
    if order.refund_amount > potential:
        anomalies.append("REFUND_EXCEEDS_DUE")
        return None, missing, anomalies
    return money(potential - order.refund_amount), missing, anomalies


def line_product_cost(line: LineInput, status: S) -> Decimal | None:
    """Coût produit consommé de la ligne (P0 : pas de livraison / retour physique partiel)."""
    if status == S.DELIVERED:
        return mul(line.quantity, line.unit_cost_snapshot)
    if status in (S.REFUSED, S.RETURNED):
        # Unités non récupérables documentées ; inconnu ⇒ incomplet (jamais « tout récupéré »).
        return mul(line.lost_quantity, line.unit_cost_snapshot)
    if status == S.UNKNOWN:
        return None
    # NEW / CONFIRMED / SHIPPED / CANCELLED : seule une perte documentée est consommée.
    if line.lost_quantity:
        return mul(line.lost_quantity, line.unit_cost_snapshot)
    return ZERO


def resolve_cost(order: OrderInput, field: str) -> Decimal | None:
    value = getattr(order.costs, field)
    if value is not None:
        return money(value)
    return None if order.status in APPLICABLE[field] else ZERO


def compute_order(order: OrderInput) -> OrderResult:
    validate_order(order)
    potential = potential_amount(order)
    revenue, missing, anomalies = realized_net_revenue(order, potential)

    line_costs = [line_product_cost(l, order.status) for l in order.lines]
    product_cost, unknown_lines = sum_known(line_costs)
    if unknown_lines:
        for line, c in zip(order.lines, line_costs, strict=True):
            if c is None:
                if order.status in (S.REFUSED, S.RETURNED) and line.lost_quantity is None:
                    missing.append(f"lines[{line.line_id}].lost_quantity")
                elif line.unit_cost_snapshot is None:
                    missing.append(f"lines[{line.line_id}].unit_cost")
                    anomalies.append("MISSING_PRODUCT_COST")
    product = None if unknown_lines else product_cost

    resolved = {f: resolve_cost(order, f) for f in COST_FIELDS}
    missing.extend(f for f, v in resolved.items() if v is None)
    costs = CostBreakdown(product_cost=product, **resolved)

    direct = add(product, *resolved.values())
    known_direct, _ = sum_known([product_cost, *resolved.values()])
    contribution = sub(revenue, direct)

    return OrderResult(
        order_id=order.order_id,
        status=order.status,
        potential_amount=potential,
        realized_net_revenue=revenue,
        costs=costs,
        direct_cost=direct,
        known_direct_cost=known_direct,
        contribution_before_ads=contribution,
        missing=tuple(dict.fromkeys(missing)),
        anomalies=tuple(dict.fromkeys(anomalies)),
    )
