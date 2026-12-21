"""Répartition au centime, rentabilité par produit et publicité (CDC §6.5)."""

from datetime import date
from decimal import Decimal as D

from factories import costs, line, order

from app.domain.enums import OrderStatus as S
from app.domain.profitability.allocation import allocate
from app.domain.profitability.lines import allocate_order
from app.domain.profitability.order import compute_order
from app.domain.profitability.summary import summarize_products, summarize_store
from app.domain.profitability.types import AdCoverageState, AdSpendItem


def test_two_lines_common_fee():
    a = allocate(D("10"), [("1", D("100")), ("2", D("50"))])
    assert a == {"1": D("6.67"), "2": D("3.33")}
    assert sum(a.values()) == D("10.00")


def test_three_equal_lines_single_cent_deterministic():
    w = [("c", D("1")), ("a", D("1")), ("b", D("1"))]
    a = allocate(D("0.01"), w)
    assert a == {"a": D("0.01"), "b": D("0.00"), "c": D("0.00")}
    assert allocate(D("0.01"), list(reversed(w))) == a


def test_unknown_amount_allocates_unknown():
    assert allocate(None, [("1", D("1"))]) == {"1": None}


def test_zero_nets_fall_back_to_quantity():
    o = order(lines=[line("1", "A", 1, "0", "0"), line("2", "B", 3, "0", "0")], shipping="40", refund="0",
              c=costs(out="20"))
    las = allocate_order(o, compute_order(o))
    assert [la.common_costs["outbound_fee"] for la in las] == [D("5.00"), D("15.00")]
    assert [la.realized_net_revenue for la in las] == [D("10.00"), D("30.00")]


def test_multiline_lines_sum_to_order_exactly():
    o = order(lines=[line("1", "A", 1, "99.99", "30"), line("2", "B", 2, "33.33", "10"),
                     line("3", "C", 1, "0.01", "0")],
              discount="7.77", shipping="19.99", refund="11.11",
              c=costs(out="31.31", ret="0", pack="5.55", com="3.33", other="0.01"))
    r = compute_order(o)
    las = allocate_order(o, r)
    assert sum(la.realized_net_revenue for la in las) == r.realized_net_revenue
    assert sum(la.direct_cost for la in las) == r.direct_cost
    assert sum(la.contribution_before_ads for la in las) == r.contribution_before_ads


def _two_sku_orders():
    return [
        order("O1", S.DELIVERED, [line("1", "A", 1, "200", "60"), line("2", "B", 1, "100", "30")],
              c=costs(out="30", ret="0", pack="6", com="6", other="0")),
        order("O2", S.REFUSED, [line("1", "A", 1, "200", "60", lost=0)], refund=None,
              c=costs(out="30", ret="10", pack="5", com="0", other="0")),
    ]


def test_sku_ads_and_unallocated_no_double_count():
    ads = [AdSpendItem(date(2026, 12, 1), D("50"), sku="A"), AdSpendItem(date(2026, 12, 1), D("20"), sku="B"),
           AdSpendItem(date(2026, 12, 2), D("100"), sku=None)]
    orders = _two_sku_orders()
    store = summarize_store(orders, ads, AdCoverageState.CONFIRMED_COMPLETE)
    prods = summarize_products(orders, ads, AdCoverageState.CONFIRMED_COMPLETE)
    a, b = prods.products
    assert a.sku == "A" and a.assigned_ad_spend == D("50.00")
    assert prods.unallocated_ad_spend == D("100.00")
    # Σ produits après pub affectée − non allouée = résultat boutique
    assert prods.reconciled_store_contribution.value == store.contribution_after_ads.value
    assert store.ad_spend.value == D("170.00")
    # SKU A présent dans une commande livrée et une refusée
    assert a.delivery_rate_closed.value == D("0.5000") and a.orders == 2


def test_product_filter_does_not_claim_store_result():
    prods = summarize_products(_two_sku_orders(), [], AdCoverageState.CONFIRMED_NONE, sku_filter={"B"})
    assert [p.sku for p in prods.products] == ["B"]
    assert prods.reconciled_store_contribution.value is None


def test_segment_hides_after_ads():
    s = summarize_store(_two_sku_orders(), None)
    assert s.contribution_after_ads.value is None
    assert s.contribution_after_ads.reason == "SEGMENT_WITHOUT_AD_ATTRIBUTION"
    assert s.contribution_before_ads.complete


def test_negative_product_alert():
    o = [order("O1", S.REFUSED, [line(lost=1)], refund=None, c=costs(out="30", ret="10", com="0"))]
    (p,) = summarize_products(o, [], AdCoverageState.CONFIRMED_NONE).products
    assert "NEGATIVE_CONTRIBUTION" in p.alerts
