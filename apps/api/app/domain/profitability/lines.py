"""Répartition d'une commande sur ses lignes (CDC §6.5).

Remise de commande, livraison facturée, remboursement et frais directs communs sont
répartis au prorata des montants nets de ligne (quantités si tous nuls). Le coût produit
est propre à chaque ligne et n'est pas réparti. Les sommes des lignes égalent exactement
les montants de la commande.
"""

from dataclasses import dataclass
from decimal import Decimal

from app.domain.enums import OrderStatus as S
from app.domain.money import ZERO, add, money, sub
from app.domain.profitability.allocation import allocate, line_weights
from app.domain.profitability.order import CLOSED_AFTER_DELIVERY, line_net, line_product_cost
from app.domain.profitability.types import COST_FIELDS, OrderInput, OrderResult


@dataclass(frozen=True)
class LineAllocation:
    order_id: str
    line_id: str
    sku: str
    status: S
    quantity: int
    lost_quantity: int | None
    net_amount: Decimal
    realized_net_revenue: Decimal | None
    product_cost: Decimal | None
    common_costs: dict[str, Decimal | None]
    direct_cost: Decimal | None
    contribution_before_ads: Decimal | None


def allocate_order(order: OrderInput, result: OrderResult) -> list[LineAllocation]:
    lines = list(order.lines)
    nets = {l.line_id: line_net(l) for l in lines}
    weights = line_weights([(l.line_id, nets[l.line_id], l.quantity) for l in lines])

    recognized = order.status in CLOSED_AFTER_DELIVERY and result.realized_net_revenue is not None
    if recognized:
        disc = allocate(order.discount, weights)
        ship = allocate(order.shipping_charge, weights)
        refund = allocate(order.refund_amount, weights)
    common = {f: allocate(getattr(result.costs, f), weights) for f in COST_FIELDS}

    out: list[LineAllocation] = []
    for l in lines:
        lid = l.line_id
        if result.realized_net_revenue is None:
            revenue = None
        elif recognized:
            revenue = money(nets[lid] - disc[lid] + ship[lid] - refund[lid])  # type: ignore[operator]
        else:
            revenue = ZERO
        product = line_product_cost(l, order.status)
        line_common = {f: common[f][lid] for f in COST_FIELDS}
        direct = add(product, *line_common.values())
        out.append(LineAllocation(
            order_id=order.order_id, line_id=lid, sku=l.sku, status=order.status, quantity=l.quantity,
            lost_quantity=l.lost_quantity, net_amount=nets[lid], realized_net_revenue=revenue,
            product_cost=product, common_costs=line_common, direct_cost=direct,
            contribution_before_ads=sub(revenue, direct),
        ))
    return out
