"""Intégration étape 5 : publicité, livraison, trésorerie, exports.

Règle clé : un versement reçu ou alloué ne change jamais la contribution (trésorerie ≠ résultat).
"""

import uuid
from decimal import Decimal as D

import pytest
from test_analytics import DEFAULTS, OM, P, get, make_store, oid
from test_imports import q, run

ORDERS = (
    "source;order_id;line;created_at;status;sku;qty;price;discount;shipping;refund;carrier;tracking\n"
    "b;A1;1;2026-12-01 10:00;Livrée;S1;1;300;0;0;0;Transporteur A;T1\n"
    "b;A2;1;2026-12-02 10:00;Refusée;S1;1;300;0;0;;Transporteur A;T2\n"
    "b;A3;1;2026-12-03 10:00;Livrée;S1;1;300;20;25;0;Transporteur B;T3\n"
    "b;A3;2;2026-12-03 10:00;Livrée;S2;2;100;20;25;0;Transporteur B;T3\n"
    "b;A4;1;2026-12-01 09:00;Expédiée;S2;1;100;0;0;;Transporteur B;T4\n"
).encode()
OMC = {**OM, "carrier": "carrier", "tracking_id": "tracking"}
DELIVERY = (b"source;order_id;status;goods_recovered;collected;withheld\n"
            b"b;A1;Livree;;300;35\nb;A2;Refusee;oui;;\n")
DM = {"source": "source", "order_id": "order_id", "raw_status": "status", "goods_recovered": "goods_recovered",
      "collected_amount": "collected", "withheld_fees": "withheld"}


@pytest.fixture
def ops(client, auth_header):
    st = make_store(client, auth_header, DEFAULTS)
    run(client, st, "PRODUCTS", b"sku;unit_cost\nS1;100\nS2;40\n", None)
    run(client, st, "ORDERS", ORDERS, OMC)
    run(client, st, "DELIVERY", DELIVERY, DM)
    return st


def post(client, st, path, body, expect=201):
    r = client.post(f"/api/v1/stores/{st['id']}{path}", headers=st["h"], json=body)
    assert r.status_code == expect, r.text
    return r.json()


def test_settlement_never_changes_contribution(client, ops, owner_engine):
    st = ops
    before = get(client, st, f"/dashboard?{P}")["summary"]
    assert before["contribution_before_ads"]["value"] == "365.00"  # 160 − 45 + 285 − 35 (A4 expédiée : 30+5+0)
    s = post(client, st, "/settlements", {"carrier": "Transporteur A", "external_reference": "VIR-1",
                                         "received_at": "2026-12-10", "received_amount": "200"})
    assert s["unallocated"] == "200.00"
    s = post(client, st, f"/settlements/{s['id']}/allocations", {"order": "A1", "amount": "200"})
    assert s["allocated"] == "200.00" and s["unallocated"] == "0.00"
    after = get(client, st, f"/dashboard?{P}")["summary"]
    for k in ("realized_revenue", "contribution_before_ads", "direct_costs", "contribution_after_ads"):
        assert after[k] == before[k], k
    assert get(client, st, f"/orders/{oid(client, st, 'A1')}")["contribution_before_ads"] == "160.00"


def test_cash_reconciliation_states(client, ops):
    st = ops
    c = get(client, st, f"/cash?{P}")
    rec = {r["external_order_id"]: r for r in c["orders"]["items"]}
    # A1 : collecté 300 − retenu 35 = 265 attendu (base COLLECTED) ; A3 : estimé sur montant dû
    assert rec["A1"]["expected"] == "265.00" and rec["A1"]["expected_basis"] == "COLLECTED"
    assert rec["A3"]["expected"] == "505.00" and rec["A3"]["expected_basis"] == "ESTIMATED"
    assert rec["A1"]["state"] == "NON_RAPPROCHE" and "A4" not in rec
    assert c["orders"]["expected"]["value"] == "770.00" and c["orders"]["expected"]["estimated_orders"] == 1
    s = post(client, st, "/settlements", {"carrier": "transporteur a", "external_reference": "VIR-1",
                                         "received_at": "2026-12-10", "received_amount": "200"})
    assert s["carrier"] == "Transporteur A"  # transporteur existant réutilisé (casse ignorée)
    post(client, st, f"/settlements/{s['id']}/allocations", {"order": "A1", "amount": "200"})
    c = get(client, st, f"/cash?{P}")
    a1 = next(r for r in c["orders"]["items"] if r["external_order_id"] == "A1")
    assert a1["state"] == "PARTIEL" and a1["balance"] == "65.00"
    assert c["orders"]["received"] == "200.00" and c["settlements_total"] == "200.00"
    assert get(client, st, f"/cash?{P}&state=PARTIEL")["orders"]["items_total"] == 1


def test_allocation_rules(client, ops):
    st = ops
    s = post(client, st, "/settlements", {"carrier": "Transporteur A", "external_reference": "VIR-2",
                                         "received_at": "2026-12-10", "received_amount": "100"})
    url = f"/settlements/{s['id']}/allocations"
    assert post(client, st, url, {"order": "A1", "amount": "100.01"}, 422)["error"]["code"] == "ALLOCATION_EXCEEDS_SETTLEMENT"
    assert post(client, st, url, {"order": "A1", "amount": "0"}, 422)["error"]["code"] == "INVALID_ALLOCATION"
    assert post(client, st, url, {"order": "NOPE", "amount": "10"}, 422)["error"]["code"] == "UNMATCHED_ORDER"
    post(client, st, url, {"order": "A1", "amount": "100"})
    assert post(client, st, url, {"order": "A1", "amount": "-30"}, 422)["error"]["code"] == "INVALID_ALLOCATION"
    s2 = post(client, st, url, {"order": "A1", "amount": "-30", "is_correction": True, "note": "Erreur de saisie"})
    assert s2["allocated"] == "70.00" and s2["allocations"][-1]["is_correction"] is True
    assert post(client, st, "/settlements", {"carrier": "Transporteur A", "external_reference": "VIR-2",
                                            "received_at": "2026-12-11", "received_amount": "5"}, 409)
    assert post(client, st, "/settlements", {"carrier": " ", "external_reference": "X",
                                            "received_at": "2026-12-11", "received_amount": "5"}, 422)


def test_ad_spend_crud_and_coverage(client, ops, owner_engine):
    st = ops
    body = {"spend_date": "2026-12-05", "channel": "META", "campaign_key": "noel", "amount": "120.50"}
    a = post(client, st, "/ad-spend", body)
    assert a["origin"] == "MANUAL" and a["amount"] == "120.50"
    assert post(client, st, "/ad-spend", body, 409)["error"]["code"] == "DUPLICATE"
    assert post(client, st, "/ad-spend", {**body, "sku": "S1"}, 409)["error"]["code"] == "AGGREGATE_DETAIL_OVERLAP"
    assert post(client, st, "/ad-spend", {**body, "sku": "ZZZ", "campaign_key": "x"}, 422)["error"]["code"] == "UNKNOWN_SKU"
    assert post(client, st, "/ad-spend", {**body, "amount": "-1"}, 422)
    post(client, st, "/ad-coverage", {"start": "2026-12-01", "end": "2026-12-31", "status": "CONFIRMED_COMPLETE"})
    lst = get(client, st, f"/ad-spend?{P}")
    assert lst["total"] == "120.50" and lst["coverage"]["state"] == "CONFIRMED_COMPLETE"
    after_ads = get(client, st, f"/dashboard?{P}")["summary"]["contribution_after_ads"]["value"]
    assert after_ads == "244.50"
    r = client.patch(f"/api/v1/stores/{st['id']}/ad-spend/{a['id']}", headers=st["h"], json={"amount": "100"})
    assert r.status_code == 200 and r.json()["coverage_invalidated"] == 1
    assert get(client, st, f"/ad-spend?{P}")["coverage"]["state"] == "UNCONFIRMED"
    assert client.delete(f"/api/v1/stores/{st['id']}/ad-spend/{a['id']}", headers=st["h"]).status_code == 204
    assert get(client, st, f"/ad-spend?{P}")["count"] == 0
    assert q(owner_engine, "SELECT count(*) FROM audit_events WHERE entity_type = 'ad_spend'")[0][0] == 3


def test_delivery_carriers_and_queue(client, ops):
    st = ops
    rep = {c["carrier"]: c for c in get(client, st, f"/delivery/carriers?{P}")["carriers"]}
    assert rep["Transporteur A"]["orders"] == 2
    assert rep["Transporteur A"]["delivery_rate_closed"]["value"] == "0.5000"
    assert rep["Transporteur A"]["avg_outbound_fee_known"] == "30.00"
    assert rep["Transporteur B"]["in_transit"] == 1 and rep["Transporteur B"]["stale_shipments"] == 1
    assert rep["Transporteur A"]["refused_returned_cost"]["value"] == "45.00"
    qd = get(client, st, f"/delivery/queue?{P}")
    assert qd["counts"]["STALE_SHIPMENT"] == 1 and qd["items"][0]["external_order_id"] == "A4"
    assert get(client, st, f"/delivery/queue?{P}&reason=UNKNOWN_STATUS")["items"] == []
    r = client.get(f"/api/v1/stores/{st['id']}/delivery/queue?reason=BAD", headers=st["h"])
    assert r.status_code == 422


def test_exports(client, ops):
    st = ops
    post(client, st, "/ad-spend", {"spend_date": "2026-12-05", "channel": "META", "campaign_key": "=HYPERLINK(1)",
                                   "amount": "10"})
    for kind in ("orders", "products", "cash", "settlements", "ad-spend"):
        r = client.get(f"/api/v1/stores/{st['id']}/exports/{kind}.csv?{P}", headers=st["h"])
        assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
        assert r.text.startswith("\ufeff")
    orders = client.get(f"/api/v1/stores/{st['id']}/exports/orders.csv?{P}", headers=st["h"]).text
    line = next(l for l in orders.splitlines() if l.startswith("b;A1;"))
    assert ";160.00;oui;" in line
    a2 = next(l for l in orders.splitlines() if l.startswith("b;A2;"))
    assert ";REFUSED;" in a2
    products = client.get(f"/api/v1/stores/{st['id']}/exports/products.csv?{P}", headers=st["h"]).text
    assert "'-" not in products and "'-" not in orders
    ads = client.get(f"/api/v1/stores/{st['id']}/exports/ad-spend.csv?{P}", headers=st["h"]).text
    assert "'=HYPERLINK(1)" in ads
    assert client.get(f"/api/v1/stores/{st['id']}/exports/secret.csv", headers=st["h"]).status_code == 422


def test_cross_tenant_operations(client, ops, auth_header):
    st = ops
    s = post(client, st, "/settlements", {"carrier": "Transporteur A", "external_reference": "V",
                                         "received_at": "2026-12-10", "received_amount": "50"})
    a = post(client, st, "/ad-spend", {"spend_date": "2026-12-05", "channel": "META", "campaign_key": "c", "amount": "1"})
    other = make_store(client, auth_header)
    h = other["h"]
    base = f"/api/v1/stores/{other['id']}"
    assert client.get(f"{base}/settlements/{s['id']}", headers=h).status_code == 404
    assert client.post(f"{base}/settlements/{s['id']}/allocations", headers=h,
                       json={"order": oid(client, st, "A1"), "amount": "1"}).status_code == 404
    assert client.patch(f"{base}/ad-spend/{a['id']}", headers=h, json={"amount": "9"}).status_code == 404
    assert client.delete(f"{base}/ad-spend/{a['id']}", headers=h).status_code == 404
    assert client.get(f"/api/v1/stores/{st['id']}/exports/orders.csv", headers=h).status_code == 404
    assert client.get(f"/api/v1/stores/{st['id']}/cash", headers=h).status_code == 404
    # Allocation vers une commande d'une autre boutique : introuvable
    s2 = post(client, other, "/settlements", {"carrier": "X", "external_reference": "V", "received_at": "2026-12-10",
                                             "received_amount": "50"})
    r = client.post(f"{base}/settlements/{s2['id']}/allocations", headers=h, json={"order": oid(client, st, "A1"), "amount": "1"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "UNMATCHED_ORDER"
    assert D(get(client, st, f"/settlements/{s['id']}")["allocated"]) == 0
