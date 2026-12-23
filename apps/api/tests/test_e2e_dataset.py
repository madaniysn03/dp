"""Le jeu E2E (apps/web/e2e/fixtures) donne exactement les montants calculés à la main dans son README."""

from pathlib import Path

from test_analytics import get, make_store, oid
from test_imports import run

FX = Path(__file__).resolve().parents[2] / "web" / "e2e" / "fixtures"
DEFAULTS = {"default_packaging_fee": "5.00", "default_commission": "10.00", "default_other_variable_cost": "0.00"}
P = "start=2026-12-10&end=2026-12-11"


def test_e2e_dataset_hand_computed(client, auth_header):
    st = make_store(client, auth_header, DEFAULTS)
    prev, _ = run(client, st, "ORDERS", (FX / "commandes_invalide.csv").read_bytes(), commit=False)
    assert prev["summary"]["groups_rejected"] == 1
    run(client, st, "ORDERS", (FX / "commandes.csv").read_bytes())
    run(client, st, "PRODUCTS", (FX / "couts_produits.csv").read_bytes())
    pid = get(client, st, "/products")["items"][0]["id"]
    pv = client.post(f"/api/v1/stores/{st['id']}/products/{pid}/apply-cost/preview", headers=st["h"],
                     json={"unit_cost": "100.00", "scope": "MISSING_ONLY"}).json()
    r = client.post(f"/api/v1/stores/{st['id']}/products/{pid}/apply-cost/confirm", headers=st["h"],
                    json={"unit_cost": "100.00", "scope": "MISSING_ONLY", "fingerprint": pv["fingerprint"]})
    assert r.status_code == 200, r.text
    run(client, st, "AD_SPEND", (FX / "depenses_publicitaires.csv").read_bytes())
    run(client, st, "DELIVERY", (FX / "livraison.csv").read_bytes())
    client.post(f"/api/v1/stores/{st['id']}/ad-coverage", headers=st["h"],
                json={"start": "2026-12-10", "end": "2026-12-11", "status": "CONFIRMED_COMPLETE"})
    s = get(client, st, f"/dashboard?{P}")["summary"]
    assert s["contribution_before_ads"]["value"] == "365.00"
    assert s["contribution_after_ads"]["value"] == "315.00"
    c = {o: get(client, st, f"/orders/{oid(client, st, o)}")["contribution_before_ads"] for o in ("E2E-1", "E2E-2", "E2E-3")}
    assert c == {"E2E-1": "155.00", "E2E-2": "-45.00", "E2E-3": "255.00"}
    run(client, st, "SETTLEMENTS", (FX / "versements.csv").read_bytes())
    run(client, st, "SETTLEMENT_ALLOCATIONS", (FX / "allocations_versements.csv").read_bytes())
    rec = {r["external_order_id"]: r for r in get(client, st, f"/cash?{P}")["orders"]["items"]}
    assert rec["E2E-1"]["state"] == "RAPPROCHE" and rec["E2E-1"]["balance"] == "0.00"
    assert get(client, st, f"/dashboard?{P}")["summary"]["contribution_after_ads"]["value"] == "315.00"
