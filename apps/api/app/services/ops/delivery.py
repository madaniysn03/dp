"""Livraison : indicateurs par transporteur et file de résolution des commandes à traiter."""

from collections import defaultdict
from datetime import UTC, datetime, timedelta
from typing import Any

from app.domain.enums import OrderStatus as S
from app.domain.money import add, money, sum_known
from app.domain.period import Period
from app.domain.profitability.summary import money_metric, ratio_metric
from app.domain.profitability.types import COST_FIELDS
from app.services.analytics.dashboard import compute_all
from app.services.analytics.loader import load_orders
from app.services.analytics.serialize import out
from app.services.api_access import StoreAccessLike

NO_CARRIER = "Sans transporteur"
QUEUE_REASONS = ("STALE_SHIPMENT", "UNKNOWN_STATUS", "LOST_QUANTITY_UNKNOWN", "MISSING_FEES", "REFUND_UNKNOWN",
                 "MISSING_PRODUCT_COST")


def _stale_cutoff(access: StoreAccessLike) -> tuple[datetime, int]:
    days = int((access.store.settings or {}).get("stale_shipment_days", 10))
    return datetime.now(UTC) - timedelta(days=days), days


def carriers_report(db, access: StoreAccessLike, period: Period) -> dict[str, Any]:
    loaded, results, invalid = compute_all(load_orders(db, access.store, period=period))
    cutoff, days = _stale_cutoff(access)
    groups: dict[str, list] = defaultdict(list)
    for lo, r in zip(loaded, results, strict=True):
        groups[lo.carrier or NO_CARRIER].append((lo, r))
    out_rows = []
    for name, pairs in sorted(groups.items(), key=lambda x: (x[0] == NO_CARRIER, x[0])):
        st = defaultdict(int)
        for lo, _ in pairs:
            st[lo.row.status] += 1
        d, ref, ret = st[S.DELIVERED], st[S.REFUSED], st[S.RETURNED]
        closed = d + ref + ret
        shipped = [r for lo, r in pairs if S(lo.row.status) in (S.SHIPPED, S.DELIVERED, S.REFUSED, S.RETURNED)]
        fees = {f: money_metric([getattr(r.costs, f) for r in shipped]) for f in ("outbound_fee", "return_fee")}
        known_out, unknown_out = sum_known([r.costs.outbound_fee for r in shipped])
        n_known = len(shipped) - unknown_out
        rr = [r for lo, r in pairs if S(lo.row.status) in (S.REFUSED, S.RETURNED)]
        stale = sum(1 for lo, _ in pairs if lo.row.status == S.SHIPPED
                    and (lo.row.shipped_at or lo.row.status_event_at or lo.row.created_at_source) < cutoff)
        out_rows.append({
            "carrier": name, "orders": len(pairs), "status_counts": dict(st),
            "in_transit": st[S.SHIPPED], "stale_shipments": stale,
            "delivery_rate_closed": out(ratio_metric(d + ret, closed)),
            "refusal_rate_closed": out(ratio_metric(ref, closed)),
            "kept_delivery_rate": out(ratio_metric(d, closed)),
            "outbound_fees": out(fees["outbound_fee"]), "return_fees": out(fees["return_fee"]),
            "carrier_fees": out(money_metric([add(r.costs.outbound_fee, r.costs.return_fee) for r in shipped])),
            "avg_outbound_fee_known": out(money(known_out / n_known)) if n_known else None,
            "outbound_fee_unknown_orders": unknown_out,
            "refused_returned_cost": out(money_metric([r.direct_cost for r in rr])),
        })
    return {"carriers": out_rows, "stale_shipment_days": days, "invalid_orders": invalid}


def resolution_queue(db, access: StoreAccessLike, period: Period, reason: str | None, limit: int = 200) -> dict[str, Any]:
    loaded, results, _ = compute_all(load_orders(db, access.store, period=period))
    cutoff, days = _stale_cutoff(access)
    counts = {k: 0 for k in QUEUE_REASONS}
    items = []
    for lo, r in sorted(zip(loaded, results, strict=True), key=lambda x: x[0].row.created_at_source):
        o = lo.row
        reasons = []
        if o.status == S.SHIPPED and (o.shipped_at or o.status_event_at or o.created_at_source) < cutoff:
            reasons.append("STALE_SHIPMENT")
        if o.status == S.UNKNOWN:
            reasons.append("UNKNOWN_STATUS")
        if any(m.endswith(".lost_quantity") for m in r.missing):
            reasons.append("LOST_QUANTITY_UNKNOWN")
        if any(m in COST_FIELDS for m in r.missing):
            reasons.append("MISSING_FEES")
        if "refund_amount" in r.missing:
            reasons.append("REFUND_UNKNOWN")
        if "MISSING_PRODUCT_COST" in r.anomalies:
            reasons.append("MISSING_PRODUCT_COST")
        for x in reasons:
            counts[x] += 1
        if reasons and (reason is None or reason in reasons):
            items.append({"id": str(o.id), "external_order_id": o.external_order_id, "source": o.source,
                          "created_at": out(o.created_at_source), "status": o.status, "raw_status": o.raw_status,
                          "carrier": lo.carrier, "tracking_id": o.tracking_id,
                          "last_event_at": out(o.status_event_at or o.shipped_at), "reasons": reasons,
                          "missing": list(r.missing)})
    return {"counts": counts, "items": items[:limit], "total": len(items), "truncated": len(items) > limit,
            "stale_shipment_days": days}
