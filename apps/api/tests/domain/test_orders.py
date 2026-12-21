"""Cas unitaires obligatoires (CDC §13.1) — calcul par commande."""

from decimal import Decimal as D

import pytest
from factories import costs, line, order

from app.domain.enums import OrderStatus as S
from app.domain.profitability.order import compute_order
from app.domain.profitability.types import DomainValidationError


def test_delivered_simple_130():
    r = compute_order(order(status=S.DELIVERED, c=costs(out="30", ret="0", pack="5", com="5", other="0")))
    assert r.realized_net_revenue == D("250.00")
    assert r.costs.product_cost == D("80.00")
    assert r.direct_cost == D("120.00")
    assert r.contribution_before_ads == D("130.00")
    assert r.complete


def test_refused_resellable_minus_45():
    r = compute_order(order(status=S.REFUSED, refund=None, lines=[line(lost=0)],
                            c=costs(out="30", ret="10", pack="5", com="0", other="0")))
    assert r.realized_net_revenue == D("0.00")
    assert r.costs.product_cost == D("0.00")
    assert r.contribution_before_ads == D("-45.00")


def test_refused_unsellable_minus_125():
    r = compute_order(order(status=S.REFUSED, refund=None, lines=[line(lost=1)],
                            c=costs(out="30", ret="10", pack="5", com="0", other="0")))
    assert r.costs.product_cost == D("80.00")
    assert r.contribution_before_ads == D("-125.00")


def test_returned_full_refund_minus_50():
    r = compute_order(order(status=S.RETURNED, refund="250", lines=[line(lost=0)],
                            c=costs(out="30", ret="10", pack="5", com="5", other="0")))
    assert r.realized_net_revenue == D("0.00")
    assert r.contribution_before_ads == D("-50.00")


def test_returned_unknown_refund_is_incomplete_not_zero():
    r = compute_order(order(status=S.RETURNED, refund=None, lines=[line(lost=0)],
                            c=costs(out="30", ret="10", pack="5", com="5", other="0")))
    assert r.realized_net_revenue is None
    assert r.contribution_before_ads is None
    assert "refund_amount" in r.missing
    assert r.known_direct_cost == D("50.00")


def test_returned_unknown_lost_quantity_is_incomplete():
    r = compute_order(order(status=S.RETURNED, refund="250", lines=[line(lost=None)]))
    assert r.costs.product_cost is None and r.contribution_before_ads is None
    assert "lines[1].lost_quantity" in r.missing


def test_shipped_open_minus_35():
    r = compute_order(order(status=S.SHIPPED, refund=None, c=costs(out="30", ret=None, pack="5", com=None, other="0")))
    assert r.realized_net_revenue == D("0.00")
    assert r.direct_cost == D("35.00")
    assert r.contribution_before_ads == D("-35.00")


def test_unknown_unit_cost_blocks_contribution():
    r = compute_order(order(status=S.DELIVERED, lines=[line(cost=None)]))
    assert r.contribution_before_ads is None
    assert "MISSING_PRODUCT_COST" in r.anomalies


def test_known_zero_unit_cost_allows_contribution():
    r = compute_order(order(status=S.DELIVERED, lines=[line(cost="0")]))
    assert r.costs.product_cost == D("0.00")
    assert r.contribution_before_ads == D("210.00")


def test_unknown_cost_field_on_applicable_status_is_unknown():
    r = compute_order(order(status=S.DELIVERED, c=costs(out=None)))
    assert r.costs.outbound_fee is None and r.contribution_before_ads is None
    assert "outbound_fee" in r.missing


def test_cost_not_applicable_by_status_is_zero():
    # Commande livrée : supplément retour non renseigné = non applicable (0), pas inconnu.
    r = compute_order(order(status=S.DELIVERED, c=costs(ret=None)))
    assert r.costs.return_fee == D("0.00") and r.complete
    # Commande annulée avant expédition : aucun frais engagé connu.
    r = compute_order(order(status=S.CANCELLED, refund=None, c=costs(None, None, None, None, None)))
    assert r.contribution_before_ads == D("0.00")


def test_cancelled_keeps_documented_costs():
    r = compute_order(order(status=S.CANCELLED, refund=None, lines=[line(lost=1)],
                            c=costs(out=None, ret=None, pack="5", com=None, other=None)))
    assert r.contribution_before_ads == D("-85.00")


def test_unknown_status_is_not_refusal():
    r = compute_order(order(status=S.UNKNOWN, refund=None))
    assert r.realized_net_revenue is None
    assert "UNKNOWN_STATUS" in r.anomalies


def test_partial_refund_discounts_and_customer_shipping():
    lines = [line("1", "A", 2, "100", "30", discount="20"), line("2", "B", 1, "60", "20")]
    r = compute_order(order(status=S.DELIVERED, lines=lines, discount="10", shipping="25", refund="40",
                            c=costs(out="30", ret="0", pack="5", com="5", other="0")))
    # potentiel = (200 − 20) + 60 − 10 + 25 = 255 ; réalisé = 255 − 40 = 215
    assert r.potential_amount == D("255.00")
    assert r.realized_net_revenue == D("215.00")
    # coûts = 2×30 + 20 + 30 + 5 + 5 = 120
    assert r.contribution_before_ads == D("95.00")


def test_refund_exceeding_due_is_anomaly():
    r = compute_order(order(status=S.DELIVERED, refund="300"))
    assert r.realized_net_revenue is None and "REFUND_EXCEEDS_DUE" in r.anomalies


def test_full_refund_realized_zero():
    r = compute_order(order(status=S.RETURNED, refund="250", lines=[line(lost=0)]))
    assert r.realized_net_revenue == D("0.00")


@pytest.mark.parametrize(
    "bad",
    [
        dict(lines=[line(qty=0)]),
        dict(lines=[line(lost=2)]),
        dict(lines=[line(discount="300")]),
        dict(discount="500"),
        dict(lines=[line("1"), line("1")]),
    ],
    ids=["zero_qty", "lost_gt_qty", "line_discount", "order_discount", "dup_line"],
)
def test_invalid_orders_rejected(bad):
    with pytest.raises(DomainValidationError):
        compute_order(order(**bad))


def test_snapshot_not_current_cost():
    # Le moteur n'utilise que le snapshot de la ligne : changer le coût courant du produit
    # (hors moteur) n'a aucun effet sans réapplication explicite du snapshot.
    r = compute_order(order(lines=[line(cost="80")]))
    assert r.costs.product_cost == D("80.00")


def test_no_float_anywhere():
    from app.domain.money import money

    with pytest.raises(TypeError):
        money(0.1)  # type: ignore[arg-type]
