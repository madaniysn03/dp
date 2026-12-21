"""Indicateurs boutique : complétude, dénominateurs nuls, publicité non confirmée (CDC §6.4, §6.6)."""

from datetime import date
from decimal import Decimal as D

from factories import costs, line, order

from app.domain.enums import OrderStatus as S
from app.domain.profitability.simulator import break_even
from app.domain.profitability.summary import daily_series, summarize_store
from app.domain.profitability.types import AdCoverageState, AdSpendItem, Metric


def test_zero_ads_ratio_is_null():
    s = summarize_store([order()], [], AdCoverageState.CONFIRMED_NONE)
    assert s.ad_spend.value == D("0.00") and s.ad_spend.complete
    assert s.revenue_to_ad_ratio.value is None
    assert s.revenue_to_ad_ratio.reason == "ZERO_OR_EMPTY_DENOMINATOR"
    assert s.contribution_after_ads.value == D("130.00")


def test_zero_revenue_rate_is_null():
    s = summarize_store([order(status=S.SHIPPED, refund=None, c=costs(com=None))], [], AdCoverageState.CONFIRMED_NONE)
    assert s.realized_revenue.value == D("0.00")
    assert s.contribution_rate.value is None
    # Commande en cours exclue du taux de livraison clôturé
    assert s.delivery_rate_closed.value is None
    assert "OPEN_ORDERS_IN_COHORT" in s.warnings


def test_unconfirmed_ads_make_after_ads_incomplete():
    s = summarize_store([order()], [], AdCoverageState.UNCONFIRMED)
    assert s.contribution_after_ads.value is None
    assert s.contribution_after_ads.known_subtotal == D("130.00")
    assert s.contribution_after_ads.reason == "AD_COVERAGE_UNCONFIRMED"


def test_confirmed_none_with_spend_is_conflict():
    s = summarize_store([order()], [AdSpendItem(date(2026, 12, 1), D("10"))], AdCoverageState.CONFIRMED_NONE)
    assert "AD_COVERAGE_CONFLICT" in s.warnings
    assert s.contribution_after_ads.value is None


def test_incomplete_orders_give_partial_subtotal_not_total():
    orders = [order("O1"), order("O2", lines=[line(cost=None)]), order("O3", status=S.UNKNOWN, refund=None)]
    s = summarize_store(orders, [], AdCoverageState.CONFIRMED_NONE)
    assert s.contribution_before_ads.value is None
    assert s.contribution_before_ads.known_subtotal == D("130.00")
    assert s.incomplete_orders == 2
    assert s.unknown_status_count == 1
    assert s.missing_product_cost_orders == 1
    assert s.realized_revenue.value is None and s.realized_revenue.known_subtotal == D("500.00")


def test_cancelled_excluded_from_potential():
    s = summarize_store([order(), order("O2", status=S.CANCELLED, refund=None)], [], AdCoverageState.CONFIRMED_NONE)
    assert s.potential_revenue == D("250.00")


def test_return_rates():
    orders = [order("O1"), order("O2", status=S.RETURNED, refund="250", lines=[line(lost=0)],
                                 c=costs(ret="10")),
              order("O3", status=S.REFUSED, refund=None, lines=[line(lost=0)], c=costs(ret="10", com="0"))]
    s = summarize_store(orders, [], AdCoverageState.CONFIRMED_NONE)
    assert s.delivery_rate_closed.value == D("0.6667")
    assert s.return_rate_after_delivery.value == D("0.5000")
    assert s.kept_delivery_rate.value == D("0.3333")
    assert s.refusal_rate_closed.value == D("0.3333")


def test_daily_series_separates_ads():
    orders = [order("O1", day=date(2026, 12, 1)), order("O2", day=date(2026, 12, 3))]
    ads = [AdSpendItem(date(2026, 12, 2), D("40"))]
    pts = daily_series(orders, ads, [date(2026, 12, d) for d in (1, 2, 3)])
    assert [p.orders for p in pts] == [1, 0, 1]
    assert pts[1].realized_revenue.value == D("0.00") and pts[1].ad_spend == D("40.00")
    assert pts[0].contribution_before_ads.value == D("130.00")


def test_break_even():
    be = break_even(Metric(D("17430.00"), True), Metric(D("7680.00"), True))
    assert be.max_ad_budget == D("7680.00") and be.min_revenue_to_ad_ratio == D("2.2695")
    neg = break_even(Metric(D("100"), True), Metric(D("-5"), True))
    assert neg.max_ad_budget is None and "Aucun budget" in neg.message
    assert not break_even(Metric(None, False), Metric(D("1"), True)).computable
