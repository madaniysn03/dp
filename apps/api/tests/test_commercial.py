"""Intégration étape 6 : démo publique en lecture seule, espace démo privé, leads, suppression de boutique."""

import uuid
from datetime import date

import pytest
from sqlalchemy.orm import Session
from test_analytics import make_store
from test_imports import q

from app.core.rate_limit import leads_limiter, public_demo_limiter
from app.services.lifecycle import seed_public_demo

ANCHOR = date(2026, 12, 21)
RANGE = "start=2026-10-22&end=2026-12-20"


@pytest.fixture(autouse=True)
def _reset_limits():
    leads_limiter.reset()
    public_demo_limiter.reset()
    yield


@pytest.fixture
def public_demo(owner_engine):
    with Session(owner_engine) as db:
        res = seed_public_demo(db, ANCHOR)
        db.commit()
    return res


def test_demo_dataset_loads_through_real_imports_and_is_complete(client, public_demo, owner_engine):
    info = client.get("/api/v1/public/demo").json()
    sid = info["store"]["id"]
    assert info["range"] == {"start": "2026-10-22", "end": "2026-12-20"} and info["store"]["is_demo"] is True
    d = client.get(f"/api/v1/public/demo/stores/{sid}/dashboard?{RANGE}").json()
    s = d["summary"]
    assert s["orders_created"] > 300
    assert d["ad_coverage"]["state"] == "CONFIRMED_COMPLETE"
    # Jeu fictif cohérent : contribution après publicité calculée (aucune donnée manquante sur les commandes clôturées)
    assert s["contribution_before_ads"]["value"] is not None and s["contribution_after_ads"]["value"] is not None
    # Déterminisme : deux chargements donnent exactement le même résultat
    with Session(owner_engine) as db:
        seed_public_demo(db, ANCHOR)
        db.commit()
    d2 = client.get(f"/api/v1/public/demo/stores/{sid}/dashboard?{RANGE}").json()
    assert d2["summary"]["contribution_after_ads"] == s["contribution_after_ads"]
    assert q(owner_engine, "SELECT count(*) FROM stores WHERE is_public_demo")[0][0] == 1
    # Aucune colonne personnelle importée
    assert q(owner_engine, "SELECT count(*) FROM import_batches WHERE store_id = :s AND jsonb_array_length("
                           "coalesce(summary->'personal_columns_ignored', '[]'::jsonb)) > 0", s=sid)[0][0] == 0


def test_public_demo_is_read_only_and_isolated(client, public_demo, auth_header):
    sid = public_demo["store_id"]
    for path in ("", "/orders", "/products", "/delivery/carriers", "/delivery/queue", "/cash", "/ad-spend",
                 "/carriers"):
        r = client.get(f"/api/v1/public/demo/stores/{sid}{path}?{RANGE}" if path else f"/api/v1/public/demo/stores/{sid}")
        assert r.status_code == 200, (path, r.text)
    oid = client.get(f"/api/v1/public/demo/stores/{sid}/orders?{RANGE}").json()["items"][0]["id"]
    assert client.get(f"/api/v1/public/demo/stores/{sid}/orders/{oid}").status_code == 200
    # Aucune écriture publique
    assert client.patch(f"/api/v1/public/demo/stores/{sid}/orders/{oid}", json={}).status_code == 405
    assert client.post(f"/api/v1/public/demo/stores/{sid}/ad-spend", json={}).status_code == 405
    # Une boutique privée n'est jamais lisible par la route publique
    st = make_store(client, auth_header)
    assert client.get(f"/api/v1/public/demo/stores/{st['id']}/dashboard").status_code == 404
    assert client.get(f"/api/v1/public/demo/stores/{st['id']}/orders").status_code == 404
    # Ni par un utilisateur connecté via les routes privées (pas membre), ni en écriture
    h = auth_header(uuid.uuid4())
    assert client.get(f"/api/v1/stores/{sid}/dashboard", headers=h).status_code == 404
    assert client.patch(f"/api/v1/stores/{sid}", headers=h, json={"name": "x"}).status_code == 404


def test_public_demo_unavailable_without_seed(client):
    r = client.get("/api/v1/public/demo")
    assert r.status_code == 503 and r.json()["error"]["code"] == "DEMO_UNAVAILABLE"


def test_private_demo_store_isolated_and_resettable(client, auth_header, owner_engine):
    h = auth_header(uuid.uuid4())
    real = client.post("/api/v1/stores", json={"name": "Ma boutique"}, headers=h).json()
    r = client.post("/api/v1/demo-store", headers=h)
    assert r.status_code == 201, r.text
    demo = r.json()["store"]
    assert demo["is_demo"] is True and demo["workspace_id"] != real["workspace_id"]
    assert client.post("/api/v1/demo-store", headers=h).status_code == 409
    period = f"start={r.json()['loaded']['start']}&end={r.json()['loaded']['end']}"
    before = client.get(f"/api/v1/stores/{demo['id']}/dashboard?{period}", headers=h).json()["summary"]
    assert before["orders_created"] > 300
    # La boutique réelle reste vide : aucune donnée démo mélangée
    assert client.get(f"/api/v1/stores/{real['id']}/orders?{period}", headers=h).json()["total"] == 0
    # Modification dans la démo puis remise à zéro → état initial
    sp = client.post(f"/api/v1/stores/{demo['id']}/ad-spend", headers=h,
                     json={"spend_date": r.json()["loaded"]["end"], "channel": "OTHER", "campaign_key": "test",
                           "amount": "1000"})
    assert sp.status_code == 201
    assert client.post(f"/api/v1/stores/{demo['id']}/demo/reset", headers=h).status_code == 200
    after = client.get(f"/api/v1/stores/{demo['id']}/dashboard?{period}", headers=h).json()["summary"]
    assert after["ad_spend"] == before["ad_spend"] and after["orders_created"] == before["orders_created"]
    # Une boutique réelle ne peut pas être « remise à zéro »
    rr = client.post(f"/api/v1/stores/{real['id']}/demo/reset", headers=h)
    assert rr.status_code == 409 and rr.json()["error"]["code"] == "NOT_DEMO"
    # Un tiers ne peut ni lire ni réinitialiser
    other = auth_header(uuid.uuid4())
    assert client.post(f"/api/v1/stores/{demo['id']}/demo/reset", headers=other).status_code == 404


def test_delete_store_leaves_no_orphans(client, auth_header, owner_engine):
    h = auth_header(uuid.uuid4())
    demo = client.post("/api/v1/demo-store", headers=h).json()["store"]
    sid = demo["id"]
    r = client.request("DELETE", f"/api/v1/stores/{sid}", headers=h, json={"confirm_name": "mauvais nom"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "CONFIRMATION_MISMATCH"
    assert client.request("DELETE", f"/api/v1/stores/{sid}", headers=auth_header(uuid.uuid4()),
                          json={"confirm_name": demo["name"]}).status_code == 404
    assert client.request("DELETE", f"/api/v1/stores/{sid}", headers=h,
                          json={"confirm_name": demo["name"]}).status_code == 204
    for t in ("orders", "order_items", "order_costs", "order_cod", "order_status_events", "products", "carriers",
              "ad_spend", "ad_coverage", "settlements", "settlement_allocations", "import_batches", "import_errors",
              "import_staged_groups", "manual_overrides", "audit_events"):
        assert q(owner_engine, f"SELECT count(*) FROM {t} WHERE store_id = :s", s=sid)[0][0] == 0, t
    assert q(owner_engine, "SELECT count(*) FROM stores WHERE id = :s", s=sid)[0][0] == 0
    assert q(owner_engine, "SELECT count(*) FROM workspaces WHERE id = :w", w=demo["workspace_id"])[0][0] == 0
    assert q(owner_engine, "SELECT count(*) FROM workspace_members WHERE workspace_id = :w",
             w=demo["workspace_id"])[0][0] == 0
    assert client.get(f"/api/v1/stores/{sid}", headers=h).status_code == 404
    assert client.get("/api/v1/stores", headers=h).json() == []
    # Recréer une boutique démo est de nouveau possible
    assert client.post("/api/v1/demo-store", headers=h).status_code == 201


def test_cannot_delete_public_demo(client, public_demo, auth_header):
    r = client.request("DELETE", f"/api/v1/stores/{public_demo['store_id']}", headers=auth_header(uuid.uuid4()),
                       json={"confirm_name": "x"})
    assert r.status_code == 404


LEAD = {"business_name": "Boutique Test SARL", "contact_name": "Prénom Test", "contact_email": "Contact@Example.com",
        "store_name": "boutique-test", "approximate_volume": "100-500", "message": "  Bonjour  ", "consent": True}


def test_leads(client, owner_engine):
    r = client.post("/api/v1/public/leads", json=LEAD)
    assert r.status_code == 201 and "Aucun email automatique" in r.json()["message"]
    rows = q(owner_engine, "SELECT contact_email, message, state, consent_at IS NOT NULL FROM leads")
    assert rows == [("contact@example.com", "Bonjour", "NEW", True)]
    bad = client.post("/api/v1/public/leads", json={**LEAD, "consent": False})
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "CONSENT_REQUIRED"
    assert client.post("/api/v1/public/leads", json={**LEAD, "contact_email": "pas-un-email"}).status_code == 422
    assert client.post("/api/v1/public/leads", json={**LEAD, "approximate_volume": "beaucoup"}).status_code == 422
    assert client.post("/api/v1/public/leads", json={**LEAD, "message": "x" * 1001}).status_code == 422
    # Champ piège rempli : même réponse, rien n'est stocké
    assert client.post("/api/v1/public/leads", json={**LEAD, "website": "http://spam"}).status_code == 201
    assert q(owner_engine, "SELECT count(*) FROM leads")[0][0] == 1


def test_leads_rate_limited(client):
    codes = [client.post("/api/v1/public/leads", json=LEAD).status_code for _ in range(6)]
    assert codes[:5] == [201] * 5 and codes[5] == 429


def test_leads_not_readable_by_app_role(app_engine, client):
    client.post("/api/v1/public/leads", json=LEAD)
    from sqlalchemy import text
    from sqlalchemy.exc import ProgrammingError
    with app_engine.connect() as c, pytest.raises(ProgrammingError):
        c.execute(text("SELECT * FROM leads")).all()
