"""Intégration étape 4 : tableau de bord, commandes, produits, paramètres — valeurs calculées à la main.

Jeu (période 2026-12-01 → 2026-12-31), tarifs par défaut : aller 30, retour 10, emballage 5, commission 5,
autres 0. Coûts : S1 = 100, S2 = 40.
- A1 livrée  : S1×1 à 300, remboursement 0        → CA 300 ; coûts 100+30+5+5 = 140 ; contribution 160
- A2 refusée : S1×1 à 300, marchandise récupérée   → CA 0 ; coûts 30+10+5 = 45 ; contribution −45
- A3 livrée  : S1×1 à 300 + S2×2 à 100, remise 20, livraison 25, remb. 0
               → CA 505 ; coûts 180+30+5+5 = 220 ; contribution 285
- A4 annulée : S2×1 à 100                            → 0
Total avant pub 400 ; pub 50 (non allouée) + 30 (S1) = 80 ; après pub 320 ; taux 320/805 = 0,3975.
"""

import uuid
from decimal import Decimal as D

import pytest
from test_imports import q, run

DEFAULTS = {"default_outbound_fee": "30", "default_return_fee": "10", "default_packaging_fee": "5",
            "default_commission": "5", "default_other_variable_cost": "0"}
P = "start=2026-12-01&end=2026-12-31"
OM = {"source": "source", "order_id": "order_id", "order_line_id": "line", "created_at": "created_at",
      "raw_status": "status", "sku": "sku", "quantity": "qty", "unit_sale_price": "price",
      "order_discount": "discount", "shipping_charge": "shipping", "refund_amount": "refund"}
ORDERS = (
    "source;order_id;line;created_at;status;sku;qty;price;discount;shipping;refund\n"
    "b;A1;1;2026-12-01 10:00;Livrée;S1;1;300;0;0;0\n"
    "b;A2;1;2026-12-02 10:00;Refusée;S1;1;300;0;0;\n"
    "b;A3;1;2026-12-03 10:00;Livrée;S1;1;300;20;25;0\n"
    "b;A3;2;2026-12-03 10:00;Livrée;S2;2;100;20;25;0\n"
    "b;A4;1;2026-12-04 10:00;Annulée;S2;1;100;0;0;\n"
).encode()
DELIVERY = b"source;order_id;status;goods_recovered\nb;A2;Refusee;oui\n"
DM = {"source": "source", "order_id": "order_id", "raw_status": "status", "goods_recovered": "goods_recovered"}
ADS = b"date;channel;campaign;amount;sku\n2026-12-02;Meta;c;50;\n2026-12-03;Meta;c;30;S1\n"
AM = {"spend_date": "date", "channel": "channel", "campaign_key": "campaign", "amount": "amount", "sku": "sku"}


def make_store(client, auth_header, settings=None):
    h = auth_header(uuid.uuid4())
    r = client.post("/api/v1/stores", json={"name": "Calc", "settings": settings or {}}, headers=h)
    assert r.status_code == 201, r.text
    return {"h": h, "id": r.json()["id"]}


@pytest.fixture
def seeded(client, auth_header):
    st = make_store(client, auth_header, DEFAULTS)
    run(client, st, "PRODUCTS", b"sku;unit_cost\nS1;100\nS2;40\n", None)
    run(client, st, "ORDERS", ORDERS, OM)
    run(client, st, "DELIVERY", DELIVERY, DM)
    run(client, st, "AD_SPEND", ADS, AM)
    return st


def get(client, st, path):
    r = client.get(f"/api/v1/stores/{st['id']}{path}", headers=st["h"])
    assert r.status_code == 200, r.text
    return r.json()


def oid(client, st, ext):
    items = get(client, st, f"/orders?{P}&q={ext}")["items"]
    return next(i["id"] for i in items if i["external_order_id"] == ext)


def test_dashboard_matches_hand_computation(client, seeded):
    st = seeded
    d = get(client, st, f"/dashboard?{P}")
    s = d["summary"]
    assert s["orders_created"] == 4
    assert s["realized_revenue"] == {"value": "805.00", "complete": True, "known_subtotal": "805.00", "reason": None}
    assert s["contribution_before_ads"]["value"] == "400.00"
    assert s["ad_spend"]["value"] == "80.00" and s["ad_spend"]["complete"] is False
    # Couverture publicitaire non confirmée : résultat après publicité indisponible, provisoire affiché
    assert s["contribution_after_ads"]["value"] is None
    assert s["contribution_after_ads"]["known_subtotal"] == "320.00"
    assert s["contribution_after_ads"]["reason"] == "AD_COVERAGE_UNCONFIRMED"
    assert d["ad_coverage"]["state"] == "UNCONFIRMED"

    r = client.post(f"/api/v1/stores/{st['id']}/ad-coverage", headers=st["h"],
                    json={"start": "2026-12-01", "end": "2026-12-31", "status": "CONFIRMED_COMPLETE"})
    assert r.status_code == 201
    s = get(client, st, f"/dashboard?{P}")["summary"]
    assert s["contribution_after_ads"]["value"] == "320.00" and s["contribution_after_ads"]["complete"]
    assert s["contribution_rate"]["value"] == "0.3975"
    assert s["delivery_rate_closed"]["value"] == "0.6667"
    assert s["refused_returned_cost_total"]["value"] == "45.00"
    assert s["costs"]["product_cost"]["value"] == "280.00"
    assert s["incomplete_orders"] == 0
    d = get(client, st, f"/dashboard?{P}")
    assert d["break_even"]["max_ad_budget"] == "400.00"
    assert d["previous"]["summary"]["orders_created"] == 0
    assert len(d["series"]) == 31 and d["series"][2]["contribution_before_ads"]["value"] == "285.00"
    assert d["series"][1]["ad_spend"] == "50.00"
    # Segment (filtre statut) : la publicité n'est jamais soustraite à un segment
    seg = get(client, st, f"/dashboard?{P}&status=DELIVERED")
    assert seg["segment"] is True
    assert seg["summary"]["contribution_before_ads"]["value"] == "445.00"
    assert seg["summary"]["contribution_after_ads"]["reason"] == "SEGMENT_WITHOUT_AD_ATTRIBUTION"


def test_products_reconcile_with_store(client, seeded):
    st = seeded
    client.post(f"/api/v1/stores/{st['id']}/ad-coverage", headers=st["h"],
                json={"start": "2026-12-01", "end": "2026-12-31", "status": "CONFIRMED_COMPLETE"})
    p = get(client, st, f"/products?{P}")
    assert p["reconciled_store_contribution"]["value"] == "320.00"
    assert p["unallocated_ad_spend"] == "50.00"
    s1 = next(i for i in p["items"] if i["sku"] == "S1")
    assert s1["summary"]["assigned_ad_spend"] == "30.00" and s1["lines_missing_cost"] == 0
    detail = get(client, st, f"/products/{s1['id']}?{P}")
    assert detail["summary"]["orders"] == 3 and len(detail["orders"]) == 3
    assert detail["cost_snapshots"] == [{"unit_cost": "100.00", "lines": 3}]


def test_orders_list_detail_sort_filters(client, seeded):
    st = seeded
    lst = get(client, st, f"/orders?{P}&sort=contribution_asc")
    assert [i["external_order_id"] for i in lst["items"]] == ["A2", "A4", "A1", "A3"]
    assert lst["totals"]["contribution_before_ads"]["value"] == "400.00"
    assert get(client, st, f"/orders?{P}&status=REFUSED")["total"] == 1
    assert get(client, st, f"/orders?{P}&page_size=2&page=2")["items"][0]["external_order_id"] == "A2"
    d = get(client, st, f"/orders/{oid(client, st, 'A3')}")
    assert d["potential_amount"] == "505.00" and d["contribution_before_ads"] == "285.00"
    assert d["costs"]["outbound_fee"] == {"value": "30.00", "provenance": "DEFAULT", "default_snapshot": "30"}
    assert d["costs"]["return_fee"]["provenance"] == "NOT_APPLICABLE"
    assert sum(D(l["contribution_before_ads"]) for l in d["line_items"]) == D("285.00")
    assert d["status_events"][0]["status"] == "DELIVERED"
    a2 = get(client, st, f"/orders/{oid(client, st, 'A2')}")
    assert a2["line_items"][0]["lost_quantity"] == 0 and a2["refund_provenance"] == "NOT_APPLICABLE"
    assert client.get(f"/api/v1/stores/{st['id']}/orders/{uuid.uuid4()}", headers=st["h"]).status_code == 404


def test_manual_correction_protected_and_validated(client, seeded, owner_engine):
    st = seeded
    a1 = oid(client, st, "A1")
    url = f"/api/v1/stores/{st['id']}/orders/{a1}"
    r = client.patch(url, headers=st["h"], json={"refund_amount": "500"})
    assert r.status_code == 422 and r.json()["error"]["field_errors"][0]["field"] == "refund_amount"
    r = client.patch(url, headers=st["h"], json={"lines": [{"line_id": "1", "lost_quantity": 2}]})
    assert r.status_code == 422
    r = client.patch(url, headers=st["h"], json={"refund_amount": "50", "reason": "Remboursement partiel client"})
    assert r.status_code == 200 and r.json()["contribution_before_ads"] == "110.00"
    assert r.json()["refund_provenance"] == "MANUAL"
    # Réimport : la correction manuelle est conservée
    prev, _ = run(client, st, "ORDERS", ORDERS, OM)
    assert prev["summary"]["issues_by_code"].get("MANUAL_OVERRIDE_CONFLICT") == 1
    assert get(client, st, f"/orders/{a1}")["refund_amount"] == "50.00"
    # Frais rendu explicitement inconnu : le tarif par défaut ne s'applique plus, commande incomplète
    r = client.patch(url, headers=st["h"], json={"costs": {"outbound_fee": None}})
    d = r.json()
    assert d["costs"]["outbound_fee"]["provenance"] == "UNKNOWN" and d["contribution_before_ads"] is None
    assert "outbound_fee" in d["missing"]
    r = client.patch(url, headers=st["h"], json={"costs": {"outbound_fee": "27.5"}})
    assert r.json()["costs"]["outbound_fee"] == {"value": "27.50", "provenance": "MANUAL", "default_snapshot": None}
    assert q(owner_engine, "SELECT count(*) FROM audit_events WHERE action = 'order.corrected'")[0][0] == 3
    assert client.patch(url, headers=st["h"], json={"costs": {"outbound_fee": "-1"}}).status_code == 422
    assert client.patch(url, headers=st["h"], json={"costs": {"outbound_fee": 1.5}}).status_code == 200


def test_apply_cost_preview_and_confirm(client, auth_header):
    st = make_store(client, auth_header, DEFAULTS)
    run(client, st, "ORDERS", ORDERS, OM)  # coûts inconnus à la création
    run(client, st, "DELIVERY", DELIVERY, DM)
    d = get(client, st, f"/dashboard?{P}")
    assert d["summary"]["contribution_before_ads"]["value"] is None
    assert d["summary"]["missing_product_cost_orders"] == 2
    prods = {p["sku"]: p for p in get(client, st, f"/products?{P}")["items"]}
    assert prods["S1"]["current_unit_cost"] is None and prods["S1"]["lines_missing_cost"] == 3
    base = f"/api/v1/stores/{st['id']}/products/{prods['S1']['id']}/apply-cost"
    pv = client.post(f"{base}/preview", headers=st["h"], json={"unit_cost": "100"}).json()
    assert pv["lines"] == 3 and pv["orders"] == 3 and pv["lines_with_previous_cost"] == 0
    bad = client.post(f"{base}/confirm", headers=st["h"], json={"unit_cost": "100", "fingerprint": "0" * 32})
    assert bad.status_code == 409 and bad.json()["error"]["code"] == "PREVIEW_STALE"
    ok = client.post(f"{base}/confirm", headers=st["h"], json={"unit_cost": "100", "fingerprint": pv["fingerprint"]})
    assert ok.json() == {"applied_lines": 3, "orders": 3}
    base2 = f"/api/v1/stores/{st['id']}/products/{prods['S2']['id']}/apply-cost"
    pv2 = client.post(f"{base2}/preview", headers=st["h"], json={"unit_cost": "40"}).json()
    client.post(f"{base2}/confirm", headers=st["h"], json={"unit_cost": "40", "fingerprint": pv2["fingerprint"]})
    assert get(client, st, f"/dashboard?{P}")["summary"]["contribution_before_ads"]["value"] == "400.00"
    # Le coût courant ne change pas l'historique
    r = client.patch(f"/api/v1/stores/{st['id']}/products/{prods['S1']['id']}", headers=st["h"],
                     json={"current_unit_cost": "120"})
    assert r.json()["current_unit_cost"] == "120.00"
    assert get(client, st, f"/dashboard?{P}")["summary"]["contribution_before_ads"]["value"] == "400.00"
    # Réimport des coûts : la correction manuelle du coût courant est protégée
    prev, _ = run(client, st, "PRODUCTS", b"sku;unit_cost\nS1;90\n", None)
    assert prev["summary"]["issues_by_code"].get("MANUAL_OVERRIDE_CONFLICT") == 1
    # Portée ALL limitée à une période : n'écrase que les lignes de cette période
    pv = client.post(f"{base}/preview", headers=st["h"],
                     json={"unit_cost": "120", "scope": "ALL", "start": "2026-12-01", "end": "2026-12-01"}).json()
    assert pv["lines"] == 1 and pv["lines_with_previous_cost"] == 1 and pv["delta_on_known"] == "-20.00"


def test_apply_defaults_to_existing_orders(client, auth_header):
    st = make_store(client, auth_header)
    run(client, st, "PRODUCTS", b"sku;unit_cost\nS1;100\nS2;40\n", None)
    run(client, st, "ORDERS", ORDERS, OM)
    run(client, st, "DELIVERY", DELIVERY, DM)
    s = get(client, st, f"/dashboard?{P}")["summary"]
    assert s["contribution_before_ads"]["value"] is None and s["incomplete_orders"] == 3  # A4 annulée : complète
    r = client.patch(f"/api/v1/stores/{st['id']}", headers=st["h"], json={"settings": DEFAULTS})
    assert r.status_code == 200 and r.json()["settings"]["default_outbound_fee"] == "30"
    # Modifier les tarifs ne change rien aux commandes existantes…
    assert get(client, st, f"/dashboard?{P}")["summary"]["contribution_before_ads"]["value"] is None
    url = f"/api/v1/stores/{st['id']}/apply-defaults"
    pv = client.post(f"{url}/preview", headers=st["h"]).json()
    assert pv["orders"] == 4 and pv["by_field"]["outbound_fee"] == 4
    assert client.post(f"{url}/confirm", headers=st["h"], json={"fingerprint": pv["fingerprint"]}).json() == {"orders": 4}
    assert get(client, st, f"/dashboard?{P}")["summary"]["contribution_before_ads"]["value"] == "400.00"
    # … et un nouveau changement de tarif ne réécrit pas les tarifs déjà figés
    client.patch(f"/api/v1/stores/{st['id']}", headers=st["h"],
                 json={"settings": {**DEFAULTS, "default_outbound_fee": "99"}})
    assert client.post(f"{url}/preview", headers=st["h"]).json()["orders"] == 0
    assert get(client, st, f"/dashboard?{P}")["summary"]["contribution_before_ads"]["value"] == "400.00"


def test_refund_policy_is_explicit(client, auth_header):
    st = make_store(client, auth_header, DEFAULTS)
    run(client, st, "PRODUCTS", b"sku;unit_cost\nS1;100\n", None)
    run(client, st, "ORDERS", b"source;order_id;line;created_at;status;sku;qty;price;discount;shipping;refund\n"
                              b"b;R1;1;2026-12-01;Livree;S1;1;300;0;0;\n", OM)
    s = get(client, st, f"/dashboard?{P}")["summary"]
    assert s["realized_revenue"]["value"] is None and s["realized_revenue"]["reason"] == "INCOMPLETE_ORDERS"
    client.patch(f"/api/v1/stores/{st['id']}", headers=st["h"],
                 json={"settings": {**DEFAULTS, "assume_no_refund_when_blank": True}})
    s = get(client, st, f"/dashboard?{P}")["summary"]
    assert s["realized_revenue"]["value"] == "300.00" and s["contribution_before_ads"]["value"] == "160.00"
    d = get(client, st, f"/orders/{oid(client, st, 'R1')}")
    assert d["refund_provenance"] == "ASSUMED_ZERO"


def test_ad_coverage_rules(client, seeded):
    st = seeded
    url = f"/api/v1/stores/{st['id']}/ad-coverage"
    r = client.post(url, headers=st["h"], json={"start": "2026-12-01", "end": "2026-12-31", "status": "CONFIRMED_NONE"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "AD_COVERAGE_CONFLICT"
    cid = client.post(url, headers=st["h"], json={"start": "2026-12-01", "end": "2026-12-15",
                                                  "status": "CONFIRMED_COMPLETE"}).json()["id"]
    # Couverture partielle de la période : non confirmée
    assert get(client, st, f"/dashboard?{P}")["ad_coverage"]["state"] == "UNCONFIRMED"
    assert get(client, st, "/dashboard?start=2026-12-01&end=2026-12-15")["ad_coverage"]["state"] == "CONFIRMED_COMPLETE"
    assert client.post(f"{url}/{cid}/invalidate", headers=st["h"]).status_code == 204
    assert get(client, st, "/dashboard?start=2026-12-01&end=2026-12-15")["ad_coverage"]["state"] == "UNCONFIRMED"


def test_period_validation(client, seeded):
    st = seeded
    for qs in ("start=2026-12-10&end=2026-12-01", "start=2025-01-01&end=2026-12-31", "start=2026-12-01"):
        r = client.get(f"/api/v1/stores/{st['id']}/dashboard?{qs}", headers=st["h"])
        assert r.status_code == 422 and r.json()["error"]["code"] == "INVALID_PERIOD"
    d = get(client, st, "/dashboard")
    assert d["period"]["days"] == 30


def test_settings_validation(client, seeded):
    st = seeded
    url = f"/api/v1/stores/{st['id']}"
    assert client.patch(url, headers=st["h"], json={"name": "  "}).status_code == 422
    assert client.patch(url, headers=st["h"], json={"settings": {"default_outbound_fee": "-3"}}).status_code == 422
    assert client.patch(url, headers=st["h"], json={"settings": {"default_outbound_fee": "1.234"}}).status_code == 422
    assert client.patch(url, headers=st["h"], json={"settings": {"stale_shipment_days": 0}}).status_code == 422
    r = client.patch(url, headers=st["h"], json={"name": "Nouveau nom"})
    assert r.json()["name"] == "Nouveau nom"


def test_cross_tenant_analytics(client, seeded, auth_header):
    st = seeded
    other = make_store(client, auth_header)
    a1 = oid(client, st, "A1")
    pid = get(client, st, f"/products?{P}")["items"][0]["id"]
    h = other["h"]
    for method, path, body in [
        ("get", f"/stores/{st['id']}/dashboard", None), ("get", f"/stores/{st['id']}/orders", None),
        ("get", f"/stores/{other['id']}/orders/{a1}", None),
        ("patch", f"/stores/{other['id']}/orders/{a1}", {"refund_amount": "1"}),
        ("patch", f"/stores/{other['id']}/products/{pid}", {"current_unit_cost": "1"}),
        ("patch", f"/stores/{st['id']}", {"name": "pirate"}),
        ("post", f"/stores/{other['id']}/products/{pid}/apply-cost/preview", {"unit_cost": "1"}),
    ]:
        r = getattr(client, method)(f"/api/v1{path}", headers=h, **({"json": body} if body else {}))
        assert r.status_code == 404, (method, path, r.status_code)
    assert get(client, st, f"/orders/{a1}")["refund_amount"] == "0.00"


def test_dashboard_performance_10k(client, auth_header):
    import time
    st = make_store(client, auth_header, DEFAULTS)
    run(client, st, "PRODUCTS", "sku;unit_cost\n".encode() + "".join(f"K{i};50\n" for i in range(50)).encode(), None)
    rows = "".join(f"b;P{i:05};1;2026-12-{(i % 28) + 1:02};Livrée;K{i % 50};1;199;0;0;0\n" for i in range(10_000))
    run(client, st, "ORDERS", ("source;order_id;line;created_at;status;sku;qty;price;discount;shipping;refund\n"
                               + rows).encode(), OM)
    t0 = time.perf_counter()
    d = get(client, st, f"/dashboard?{P}")
    t1 = time.perf_counter()
    get(client, st, f"/orders?{P}&sort=contribution_desc")
    t2 = time.perf_counter()
    print(f"\n[perf] dashboard 10 000 commandes : {t1 - t0:.2f} s ; liste triée : {t2 - t1:.2f} s")
    assert d["summary"]["orders_created"] == 10_000
    assert d["summary"]["contribution_before_ads"]["value"] == "1090000.00"  # (199−50−30−5−5−0)×10 000
    assert t1 - t0 < 5 and t2 - t1 < 5


