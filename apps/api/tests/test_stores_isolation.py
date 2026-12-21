"""Création de boutique et isolation entre espaces (API + RLS)."""

import uuid
from decimal import Decimal

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError

from app.db.session import get_sessionmaker, set_tenant


def _create(client, headers, name="Boutique A", **extra):
    return client.post("/api/v1/stores", json={"name": name, **extra}, headers=headers)


def test_create_store_and_me(client, auth_header):
    h = auth_header(uuid.uuid4())
    r = _create(client, h, settings={"default_outbound_fee": "30.00"})
    assert r.status_code == 201, r.text
    store = r.json()
    assert store["currency"] == "MAD" and store["timezone"] == "Africa/Casablanca"
    assert store["role"] == "OWNER"
    # Montant sérialisé en chaîne décimale ; tarif non renseigné = null (inconnu), pas 0.
    assert store["settings"]["default_outbound_fee"] == "30.00"
    assert store["settings"]["default_packaging_fee"] is None
    me = client.get("/api/v1/me", headers=h).json()
    assert [s["id"] for s in me["stores"]] == [store["id"]]


def test_single_real_store_per_user(client, auth_header):
    h = auth_header(uuid.uuid4())
    assert _create(client, h).status_code == 201
    r = _create(client, h, name="Deuxième")
    assert r.status_code == 409 and r.json()["error"]["code"] == "STORE_LIMIT"


def test_currency_other_than_mad_rejected(client, auth_header):
    r = _create(client, auth_header(), currency="EUR")
    assert r.status_code == 422
    assert r.json()["error"]["field_errors"][0]["field"] == "currency"


def test_cross_tenant_store_is_404(client, auth_header):
    a, b = auth_header(uuid.uuid4()), auth_header(uuid.uuid4())
    store_a = _create(client, a).json()
    assert client.get(f"/api/v1/stores/{store_a['id']}", headers=a).status_code == 200
    r = client.get(f"/api/v1/stores/{store_a['id']}", headers=b)
    assert r.status_code == 404
    assert client.get("/api/v1/stores", headers=b).json() == []
    assert client.get(f"/api/v1/stores/{uuid.uuid4()}", headers=a).status_code == 404


# ── RLS : vérifications directes avec le rôle applicatif ──────────────────────────


@pytest.fixture
def two_tenants(client, auth_header, owner_engine):
    ua, ub = uuid.uuid4(), uuid.uuid4()
    sa = _create(client, auth_header(ua), name="A").json()["id"]
    sb = _create(client, auth_header(ub), name="B").json()["id"]
    with owner_engine.begin() as c:
        for sid, sku in ((sa, "SKU-A"), (sb, "SKU-B")):
            c.execute(text("INSERT INTO products (id, store_id, sku, current_unit_cost, active) "
                           "VALUES (gen_random_uuid(), :s, :k, 80, true)"), {"s": sid, "k": sku})
    return {"ua": ua, "ub": ub, "sa": uuid.UUID(sa), "sb": uuid.UUID(sb)}


def _session(user_id, store_id):
    s = get_sessionmaker()()
    set_tenant(s, user_id=user_id, store_id=store_id)
    return s


def test_rls_member_sees_only_own_store(two_tenants):
    t = two_tenants
    with _session(t["ua"], t["sa"]) as s:
        assert s.execute(text("SELECT sku FROM products")).scalars().all() == ["SKU-A"]
        assert len(s.execute(text("SELECT id FROM stores")).all()) == 1


def test_rls_store_context_of_other_tenant_returns_nothing(two_tenants):
    t = two_tenants
    # Même si le code applicatif positionnait par erreur la boutique d'un autre espace…
    with _session(t["ua"], t["sb"]) as s:
        assert s.execute(text("SELECT sku FROM products")).all() == []
        n = s.execute(text("UPDATE products SET current_unit_cost = 0")).rowcount
        assert n == 0
        s.rollback()


def test_rls_insert_into_other_store_rejected(two_tenants):
    t = two_tenants
    with _session(t["ua"], t["sb"]) as s:
        with pytest.raises(DBAPIError):
            s.execute(text("INSERT INTO products (id, store_id, sku, active) "
                           "VALUES (gen_random_uuid(), :s, 'X', true)"), {"s": t["sb"]})
            s.flush()
        s.rollback()


def test_rls_no_context_sees_nothing(two_tenants):
    with get_sessionmaker()() as s:
        assert s.execute(text("SELECT id FROM products")).all() == []
        assert s.execute(text("SELECT id FROM stores")).all() == []
        assert s.execute(text("SELECT id FROM workspaces")).all() == []


def test_rls_cannot_join_foreign_workspace(two_tenants, owner_engine):
    t = two_tenants
    with owner_engine.connect() as c:
        ws_a = c.execute(text("SELECT workspace_id FROM stores WHERE id = :s"), {"s": t["sa"]}).scalar_one()
    with _session(t["ub"], None) as s:
        with pytest.raises(DBAPIError):
            s.execute(text("INSERT INTO workspace_members (id, workspace_id, auth_user_id, role) "
                           "VALUES (gen_random_uuid(), :w, :u, 'OWNER')"), {"w": ws_a, "u": t["ub"]})
        s.rollback()


def test_app_role_cannot_ddl_or_read_leads():
    with get_sessionmaker()() as s:
        with pytest.raises(DBAPIError):
            s.execute(text("CREATE TABLE hack (id int)"))
        s.rollback()
        s.execute(text("INSERT INTO leads (id, business_name, contact_name, contact_email, approximate_volume,"
                       " consent_at, state, created_at) VALUES (gen_random_uuid(), 'B', 'C', 'c@example.test',"
                       " '50-200', now(), 'NEW', now())"))
        with pytest.raises(DBAPIError):
            s.execute(text("SELECT * FROM leads"))
        s.rollback()


def test_public_demo_readable_not_writable(two_tenants, owner_engine):
    t = two_tenants
    with owner_engine.begin() as c:
        c.execute(text("UPDATE stores SET is_demo = true, is_public_demo = true WHERE id = :s"), {"s": t["sb"]})
    # Visiteur sans session : lecture seule de la démo publique.
    with _session(None, t["sb"]) as s:
        assert s.execute(text("SELECT sku FROM products")).scalars().all() == ["SKU-B"]
        assert s.execute(text("UPDATE products SET current_unit_cost = 1")).rowcount == 0
        s.rollback()


def test_composite_fk_blocks_cross_store_reference(two_tenants, owner_engine):
    t = two_tenants
    with pytest.raises(IntegrityError):
        with owner_engine.begin() as c:
            pid_b = c.execute(text("SELECT id FROM products WHERE store_id = :s"), {"s": t["sb"]}).scalar_one()
            oid = uuid.uuid4()
            c.execute(text("INSERT INTO orders (id, store_id, source, external_order_id, created_at_source, status,"
                           " discount, shipping_charge, created_at, updated_at) VALUES (:o, :s, 'csv', 'A-1', now(),"
                           " 'NEW', 0, 0, now(), now())"), {"o": oid, "s": t["sa"]})
            c.execute(text("INSERT INTO order_items (id, store_id, order_id, external_line_id, product_id, quantity,"
                           " unit_sale_price, line_discount, created_at, updated_at) VALUES (gen_random_uuid(), :s, :o,"
                           " '1', :p, 1, 249, 0, now(), now())"), {"s": t["sa"], "o": oid, "p": pid_b})


def test_money_constraints(two_tenants, owner_engine):
    with pytest.raises(IntegrityError):
        with owner_engine.begin() as c:
            c.execute(text("UPDATE products SET current_unit_cost = -1 WHERE store_id = :s"),
                      {"s": two_tenants["sa"]})
    with owner_engine.connect() as c:
        v = c.execute(text("SELECT current_unit_cost FROM products WHERE store_id = :s"),
                      {"s": two_tenants["sa"]}).scalar_one()
        assert v == Decimal("80.00")
