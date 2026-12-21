from datetime import date
from decimal import Decimal as D

from app.domain.enums import OrderStatus as S
from app.domain.profitability.types import LineInput, OrderCostsInput, OrderInput


def line(line_id="1", sku="SKU-A", qty=1, price="250", cost="80", lost=None, discount="0"):
    return LineInput(line_id, sku, qty, D(price), D(discount), None if cost is None else D(cost), lost)


def costs(out="30", ret="0", pack="5", com="5", other="0"):
    f = lambda v: None if v is None else D(v)  # noqa: E731
    return OrderCostsInput(f(out), f(ret), f(pack), f(com), f(other))


def order(oid="O1", status=S.DELIVERED, lines=None, refund="0", discount="0", shipping="0", c=None,
          day=date(2026, 12, 1)):
    return OrderInput(
        order_id=oid, status=status, lines=tuple(lines or [line()]),
        discount=D(discount), shipping_charge=D(shipping),
        refund_amount=None if refund is None else D(refund),
        costs=c or costs(), created_day=day,
    )


def reference_100():
    """Cas contractuel §6.8 (synthétique)."""
    out = []
    for i in range(100):
        if i < 70:
            out.append(order(f"R{i:03}", S.DELIVERED, [line(price="249", cost="80")], refund="0",
                             c=costs(out="30", ret="0", pack="5", com="5", other="0")))
        else:
            out.append(order(f"R{i:03}", S.REFUSED, [line(price="249", cost="80", lost=0)], refund=None,
                             c=costs(out="30", ret="10", pack="5", com="0", other="0")))
    return out
