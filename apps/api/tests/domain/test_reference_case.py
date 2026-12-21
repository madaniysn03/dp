"""Cas de référence contractuel (CDC §6.8) : résultat au centime près."""

import json
from datetime import date
from decimal import Decimal as D
from pathlib import Path

from factories import reference_100

from app.domain.profitability.summary import summarize_products, summarize_store
from app.domain.profitability.types import AdCoverageState, AdSpendItem

EXPECTED = json.loads(
    (Path(__file__).resolve().parents[4] / "fixtures/expected/reference_100_orders.json").read_text()
)["expected"]

ADS = [AdSpendItem(date(2026, 12, 1), D("4000.00"), sku=None, channel="META", campaign_key="c1")]


def test_reference_100_orders():
    s = summarize_store(reference_100(), ADS, AdCoverageState.CONFIRMED_COMPLETE)
    got = {
        "potential_revenue": s.potential_revenue,
        "realized_revenue": s.realized_revenue.value,
        "product_cost": s.costs["product_cost"].value,
        "outbound_fee": s.costs["outbound_fee"].value,
        "return_fee": s.costs["return_fee"].value,
        "packaging_fee": s.costs["packaging_fee"].value,
        "commission": s.costs["commission"].value,
        "direct_costs": s.direct_costs.value,
        "contribution_before_ads": s.contribution_before_ads.value,
        "ad_spend": s.ad_spend.value,
        "contribution_after_ads": s.contribution_after_ads.value,
        "contribution_rate": s.contribution_rate.value,
        "delivery_rate_closed": s.delivery_rate_closed.value,
        "revenue_to_ad_ratio": s.revenue_to_ad_ratio.value,
    }
    assert {k: str(v) for k, v in got.items()} == EXPECTED
    assert s.contribution_after_ads.complete and s.contribution_rate.complete
    assert s.incomplete_orders == 0
    assert s.refusal_rate_closed.value == D("0.3000")
    assert s.costs["other_variable_cost"].value == D("0.00")
    # Coût des refus : 30 × (30 + 10 + 5) = 1 350
    assert s.refused_returned_cost_total.value == D("1350.00")
    assert s.ad_cost_per_delivered_order.value == D("57.14")
    assert s.average_realized_basket.value == D("249.00")


def test_reference_product_reconciliation():
    p = summarize_products(reference_100(), ADS, AdCoverageState.CONFIRMED_COMPLETE)
    (prod,) = p.products
    assert prod.contribution_before_ads.value == D("7680.00")
    assert prod.assigned_ad_spend == D("0.00")
    assert p.unallocated_ad_spend == D("4000.00")
    assert p.reconciled_store_contribution.value == D("3680.00")
    assert prod.units_delivered == 70 and prod.units_lost == 0
