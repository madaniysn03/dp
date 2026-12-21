"""Agrégats de boutique et par produit sur une cohorte de commandes (CDC §6.4–6.6).

Cohorte = commandes créées dans la période, avec leur état courant connu.
Publicité = flux journaliers de la période ; rapprochement avec la cohorte indicatif.
"""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from app.domain.enums import OrderStatus as S
from app.domain.money import ZERO, money, ratio, sum_known
from app.domain.profitability.lines import LineAllocation, allocate_order
from app.domain.profitability.order import compute_order
from app.domain.profitability.types import (
    AdCoverageState,
    AdSpendItem,
    Metric,
    OrderInput,
    OrderResult,
)

COMPONENTS = ("product_cost", "outbound_fee", "return_fee", "packaging_fee", "commission", "other_variable_cost")

REASON_INCOMPLETE_ORDERS = "INCOMPLETE_ORDERS"
REASON_AD_UNCONFIRMED = "AD_COVERAGE_UNCONFIRMED"
REASON_ZERO_DENOMINATOR = "ZERO_OR_EMPTY_DENOMINATOR"
REASON_SEGMENT_NO_ATTRIBUTION = "SEGMENT_WITHOUT_AD_ATTRIBUTION"
REASON_UNALLOCATED_ADS = "UNALLOCATED_AD_SPEND_EXISTS"


def money_metric(values: list[Decimal | None]) -> Metric:
    known, unknown = sum_known(values)
    if unknown:
        return Metric(None, False, known, REASON_INCOMPLETE_ORDERS)
    return Metric(known, True, known)


def ratio_metric(num: Metric | Decimal | int | None, den: Metric | Decimal | int | None,
                 *, extra_incomplete: bool = False, reason: str | None = None) -> Metric:
    n = num.value if isinstance(num, Metric) else num
    d = den.value if isinstance(den, Metric) else den
    complete = not extra_incomplete and all(not isinstance(x, Metric) or x.complete for x in (num, den))
    if n is None or d is None:
        return Metric(None, False, None, reason or REASON_INCOMPLETE_ORDERS)
    r = ratio(n, d)
    if r is None:
        return Metric(None, complete, None, REASON_ZERO_DENOMINATOR)
    return Metric(r, complete, r, reason if not complete else None)


@dataclass(frozen=True)
class AdTotals:
    total: Decimal
    unallocated: Decimal
    by_sku: dict[str, Decimal]
    coverage: AdCoverageState
    coverage_conflict: bool  # dépenses > 0 alors que « aucune dépense » a été confirmé

    @property
    def confirmed(self) -> bool:
        return self.coverage != AdCoverageState.UNCONFIRMED and not self.coverage_conflict


def ad_totals(items: list[AdSpendItem], coverage: AdCoverageState) -> AdTotals:
    by_sku: dict[str, Decimal] = defaultdict(lambda: ZERO)
    unallocated = ZERO
    for it in items:
        if it.amount < 0:
            raise ValueError("Dépense publicitaire négative.")
        if it.sku:
            by_sku[it.sku] = money(by_sku[it.sku] + it.amount)
        else:
            unallocated = money(unallocated + it.amount)
    total = money(unallocated + sum(by_sku.values(), ZERO))
    conflict = coverage == AdCoverageState.CONFIRMED_NONE and total > 0
    return AdTotals(total, unallocated, dict(by_sku), coverage, conflict)


@dataclass
class StoreSummary:
    orders_created: int
    status_counts: dict[str, int]
    potential_revenue: Decimal
    realized_revenue: Metric
    costs: dict[str, Metric]
    direct_costs: Metric
    contribution_before_ads: Metric
    ad_spend: Metric
    contribution_after_ads: Metric
    contribution_rate: Metric
    delivery_rate_closed: Metric
    refusal_rate_closed: Metric
    return_rate_after_delivery: Metric
    kept_delivery_rate: Metric
    average_realized_basket: Metric
    ad_cost_per_delivered_order: Metric
    revenue_to_ad_ratio: Metric
    refused_returned_costs: dict[str, Metric]
    refused_returned_cost_total: Metric
    incomplete_orders: int
    unknown_status_count: int
    missing_product_cost_orders: int
    ad_coverage: AdCoverageState
    warnings: list[str] = field(default_factory=list)


def summarize_store(
    orders: list[OrderInput],
    ad_items: list[AdSpendItem] | None,
    coverage: AdCoverageState = AdCoverageState.UNCONFIRMED,
    results: list[OrderResult] | None = None,
) -> StoreSummary:
    """ad_items=None : segment (filtre statut / transporteur) sans attribution publicitaire →
    les indicateurs après publicité sont masqués au lieu de soustraire toute la publicité."""
    results = results if results is not None else [compute_order(o) for o in orders]
    counts = {s.value: 0 for s in S}
    for r in results:
        counts[r.status.value] += 1
    d, ret, ref = counts[S.DELIVERED], counts[S.RETURNED], counts[S.REFUSED]
    closed, delivered_any = d + ret + ref, d + ret

    potential = money(sum((r.potential_amount for r in results if r.status != S.CANCELLED), ZERO))
    revenue = money_metric([r.realized_net_revenue for r in results])
    costs = {c: money_metric([getattr(r.costs, c) for r in results]) for c in COMPONENTS}
    direct = money_metric([r.direct_cost for r in results])
    before = money_metric([r.contribution_before_ads for r in results])
    incomplete = sum(1 for r in results if not r.complete)
    warnings: list[str] = []

    if ad_items is None:
        ads = Metric(None, False, None, REASON_SEGMENT_NO_ATTRIBUTION)
        after = Metric(None, False, None, REASON_SEGMENT_NO_ATTRIBUTION)
        ad_ok = False
    else:
        totals = ad_totals(ad_items, coverage)
        ad_ok = totals.confirmed
        if totals.coverage_conflict:
            warnings.append("AD_COVERAGE_CONFLICT")
        ads = Metric(totals.total, ad_ok, totals.total, None if ad_ok else REASON_AD_UNCONFIRMED)
        known_after = money(before.known_subtotal - totals.total) if before.known_subtotal is not None else None
        if before.complete and ad_ok:
            after = Metric(money(before.value - totals.total), True, known_after)  # type: ignore[operator]
        else:
            after = Metric(None, False, known_after,
                           REASON_INCOMPLETE_ORDERS if not before.complete else REASON_AD_UNCONFIRMED)
    if incomplete:
        warnings.append("INCOMPLETE_ORDERS")
    if counts[S.SHIPPED] or counts[S.NEW] or counts[S.CONFIRMED]:
        warnings.append("OPEN_ORDERS_IN_COHORT")

    rr = [r for r in results if r.status in (S.REFUSED, S.RETURNED)]
    rr_costs = {c: money_metric([getattr(r.costs, c) for r in rr]) for c in COMPONENTS}

    return StoreSummary(
        orders_created=len(results),
        status_counts=counts,
        potential_revenue=potential,
        realized_revenue=revenue,
        costs=costs,
        direct_costs=direct,
        contribution_before_ads=before,
        ad_spend=ads,
        contribution_after_ads=after,
        contribution_rate=ratio_metric(after, revenue),
        delivery_rate_closed=ratio_metric(delivered_any, closed),
        refusal_rate_closed=ratio_metric(ref, closed),
        return_rate_after_delivery=ratio_metric(ret, delivered_any),
        kept_delivery_rate=ratio_metric(d, closed),
        average_realized_basket=_money_div(revenue, delivered_any),
        ad_cost_per_delivered_order=_money_div(ads, delivered_any),
        revenue_to_ad_ratio=ratio_metric(revenue, ads),
        refused_returned_costs=rr_costs,
        refused_returned_cost_total=money_metric([r.direct_cost for r in rr]),
        incomplete_orders=incomplete,
        unknown_status_count=counts[S.UNKNOWN],
        missing_product_cost_orders=sum(1 for r in results if "MISSING_PRODUCT_COST" in r.anomalies),
        ad_coverage=coverage if ad_items is not None else AdCoverageState.UNCONFIRMED,
        warnings=warnings,
    )


def _money_div(num: Metric, count: int) -> Metric:
    if num.value is None:
        return Metric(None, False, None, num.reason)
    if count == 0:
        return Metric(None, num.complete, None, REASON_ZERO_DENOMINATOR)
    return Metric(money(num.value / count), num.complete, None, num.reason)


# ── Rentabilité par produit ─────────────────────────────────────────────────────


@dataclass
class ProductSummary:
    sku: str
    orders: int
    units_ordered: int
    units_delivered: int
    units_lost: int
    units_lost_unknown: bool
    realized_revenue: Metric
    costs: dict[str, Metric]
    direct_costs: Metric
    contribution_before_ads: Metric
    assigned_ad_spend: Decimal
    contribution_after_assigned_ads: Metric
    delivery_rate_closed: Metric  # commandes contenant le SKU (multi-SKU comptées pour chaque SKU)
    alerts: list[str]


@dataclass
class ProductBreakdown:
    products: list[ProductSummary]
    unallocated_ad_spend: Decimal
    # Σ contributions produits après publicité affectée − publicité non allouée
    reconciled_store_contribution: Metric


def summarize_products(
    orders: list[OrderInput],
    ad_items: list[AdSpendItem],
    coverage: AdCoverageState = AdCoverageState.UNCONFIRMED,
    sku_filter: set[str] | None = None,
) -> ProductBreakdown:
    allocations: dict[str, list[LineAllocation]] = defaultdict(list)
    for o in orders:
        for la in allocate_order(o, compute_order(o)):
            allocations[la.sku].append(la)
    totals = ad_totals(ad_items, coverage)
    ad_ok = totals.confirmed

    products: list[ProductSummary] = []
    for sku in sorted(set(allocations) | set(totals.by_sku)):
        if sku_filter is not None and sku not in sku_filter:
            continue
        lines = allocations.get(sku, [])
        order_status = {la.order_id: la.status for la in lines}
        closed = sum(1 for s in order_status.values() if s in (S.DELIVERED, S.RETURNED, S.REFUSED))
        delivered = sum(1 for s in order_status.values() if s in (S.DELIVERED, S.RETURNED))
        lost_known = [la.lost_quantity for la in lines if la.status in (S.REFUSED, S.RETURNED)]
        revenue = money_metric([la.realized_net_revenue for la in lines])
        costs = {"product_cost": money_metric([la.product_cost for la in lines])}
        for f in COMPONENTS[1:]:
            costs[f] = money_metric([la.common_costs[f] for la in lines])
        direct = money_metric([la.direct_cost for la in lines])
        before = money_metric([la.contribution_before_ads for la in lines])
        assigned = totals.by_sku.get(sku, ZERO)
        if before.complete and ad_ok:
            after = Metric(money(before.value - assigned), True, None)  # type: ignore[operator]
        else:
            after = Metric(None, False,
                           money(before.known_subtotal - assigned) if before.known_subtotal is not None else None,
                           REASON_INCOMPLETE_ORDERS if not before.complete else REASON_AD_UNCONFIRMED)
        alerts: list[str] = []
        if not before.complete:
            alerts.append("INCOMPLETE_PROFITABILITY")
        if any(la.product_cost is None and la.status == S.DELIVERED for la in lines):
            alerts.append("MISSING_PRODUCT_COST")
        shown = after if after.value is not None else before
        if shown.value is not None and shown.value < 0:
            alerts.append("NEGATIVE_CONTRIBUTION")
        products.append(ProductSummary(
            sku=sku, orders=len(order_status), units_ordered=sum(la.quantity for la in lines),
            units_delivered=sum(la.quantity for la in lines if la.status == S.DELIVERED),
            units_lost=sum(q for q in lost_known if q), units_lost_unknown=any(q is None for q in lost_known),
            realized_revenue=revenue, costs=costs, direct_costs=direct, contribution_before_ads=before,
            assigned_ad_spend=assigned, contribution_after_assigned_ads=after,
            delivery_rate_closed=ratio_metric(delivered, closed), alerts=alerts,
        ))

    if sku_filter is None:
        afters = [p.contribution_after_assigned_ads for p in products]
        if all(a.complete for a in afters) and ad_ok:
            reconciled = Metric(money(sum((a.value for a in afters), ZERO) - totals.unallocated), True)  # type: ignore[misc]
        else:
            reconciled = Metric(None, False, None, REASON_INCOMPLETE_ORDERS)
    else:
        reconciled = Metric(None, False, None, "PRODUCT_FILTER_ACTIVE")
    return ProductBreakdown(products, totals.unallocated, reconciled)


# ── Série quotidienne ───────────────────────────────────────────────────────────


@dataclass(frozen=True)
class DailyPoint:
    day: date
    orders: int
    realized_revenue: Metric
    contribution_before_ads: Metric
    ad_spend: Decimal  # dépenses du jour (flux), affichées séparément


def daily_series(orders: list[OrderInput], ad_items: list[AdSpendItem], days: list[date]) -> list[DailyPoint]:
    by_day: dict[date, list[OrderResult]] = defaultdict(list)
    for o in orders:
        if o.created_day is None:
            raise ValueError("created_day requis pour la série quotidienne.")
        by_day[o.created_day].append(compute_order(o))
    ads: dict[date, Decimal] = defaultdict(lambda: ZERO)
    for it in ad_items:
        ads[it.spend_date] = money(ads[it.spend_date] + it.amount)
    out = []
    for d in days:
        rs = by_day.get(d, [])
        out.append(DailyPoint(
            day=d, orders=len(rs),
            realized_revenue=money_metric([r.realized_net_revenue for r in rs]),
            contribution_before_ads=money_metric([r.contribution_before_ads for r in rs]),
            ad_spend=ads.get(d, ZERO),
        ))
    return out
