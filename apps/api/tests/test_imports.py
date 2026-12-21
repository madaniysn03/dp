"""Intégration imports CSV : parcours complet, idempotence, conflits, erreurs, isolation (CDC §13.2)."""

import json
import time
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal as D
from pathlib import Path

import pytest
from sqlalchemy import text

TPL = Path(__file__).resolve().parents[3] / "fixtures" / "csv_templates"

ORDERS_MAP = {"source": "source", "order_id": "order_id", "order_line_id": "order_line_id",
              "created_at": "created_at", "raw_status": "status", "status_event_at": "status_date", "sku": "sku",
              "product_name": "product_name", "quantity": "quantity", "unit_sale_price": "unit_sale_price",
              "line_discount": "line_discount", "order_discount": "order_discount",
              "shipping_charge": "shipping_charge", "refund_amount": "refund_amount", "channel": "channel",
              "campaign_key": "campaign", "tracking_id": "tracking_id", "carrier": "carrier"}
FR = {"decimal_separator": ","}


@pytest.fixture
def store(client, auth_header):
    uid = uuid.uuid4()
    h = auth_header(uid)
    sid = client.post("/api/v1/stores", json={"name": "Import test"}, headers=h).json()["id"]
    return {"h": h, "id": sid, "uid": uid}


def run(client, store, itype, data, mapping=None, options=None, *, commit=True, allow_partial=False,
        replace_manual=False, expect_commit=200):
    if mapping is None:
        mapping = client.post(f"/api/v1/stores/{store['id']}/imports/analyze", headers=store["h"],
                              data={"import_type": itype}, files={"file": ("f.csv", data, "text/csv")}
                              ).json()["suggested_mapping"]
    r = client.post(f"/api/v1/stores/{store['id']}/imports/preview", headers=store["h"],
                    data={"import_type": itype, "mapping": json.dumps(mapping),
                          "options": json.dumps(options or {}), "source": "test"},
                    files={"file": ("f.csv", data, "text/csv")})
    assert r.status_code == 200, r.text
    prev = r.json()
    if not commit:
        return prev, None
    c = client.post(f"/api/v1/stores/{store['id']}/imports/{prev['batch_id']}/commit", headers=store["h"],
                    json={"allow_partial": allow_partial, "replace_manual": replace_manual})
    assert c.status_code == expect_commit, c.text
    return prev, c.json()


def q(owner_engine, sql, **params):
    with owner_engine.connect() as c:
        return c.execute(text(sql), params).all()


def tpl(name):
    return (TPL / name).read_bytes()


def full_flow(client, store):
    run(client, store, "ORDERS", tpl("commandes.csv"), ORDERS_MAP, FR)
    run(client, store, "PRODUCTS", tpl("couts_produits.csv"), None, FR)
    run(client, store, "DELIVERY", tpl("livraison.csv"), None, FR)
    run(client, store, "AD_SPEND", tpl("depenses_publicitaires.csv"),
        {"spend_date": "date", "channel": "channel", "campaign_key": "campaign", "amount": "amount", "sku": "sku",
         "source_reference": "reference"}, FR)
    run(client, store, "SETTLEMENTS", tpl("versements.csv"),
        {"carrier": "carrier", "settlement_ref": "settlement_ref", "settlement_date": "settlement_date",
         "received_amount": "received_amount", "note": "note"}, FR)
    run(client, store, "SETTLEMENT_ALLOCATIONS", tpl("allocations_versements.csv"),
        {"carrier": "carrier", "settlement_ref": "settlement_ref", "order_id": "order_id",
         "allocated_amount": "allocated_amount", "allocation_ref": "allocation_ref", "note": "note"}, FR)


def test_full_flow_templates(client, store, owner_engine):
    full_flow(client, store)
    sid = store["id"]
    orders = q(owner_engine, "SELECT external_order_id, status, shipping_charge, discount, refund_amount "
                             "FROM orders WHERE store_id = :s ORDER BY 1", s=sid)
    assert [(o[0], o[1]) for o in orders] == [("CMD-1001", "DELIVERED"), ("CMD-1002", "REFUSED"),
                                              ("CMD-1003", "SHIPPED")]
    # Commande multi-lignes : frais et remise de niveau commande comptés une seule fois
    assert orders[2][2] == D("25.00") and orders[2][3] == D("10.00")
    # Remboursement vide ⇒ inconnu (NULL), jamais 0
    assert orders[1][4] is None and orders[0][4] == D("0.00")
    assert q(owner_engine, "SELECT count(*) FROM order_items WHERE store_id = :s", s=sid)[0][0] == 4
    # Coûts importés APRÈS les commandes : snapshots restés inconnus (pas d'application rétroactive)
    assert q(owner_engine, "SELECT count(*) FROM order_items WHERE store_id = :s AND unit_cost_snapshot IS NULL",
             s=sid)[0][0] == 4
    costs = q(owner_engine, "SELECT o.external_order_id, c.outbound_fee, c.return_fee FROM order_costs c "
                            "JOIN orders o ON o.id = c.order_id WHERE c.store_id = :s ORDER BY 1", s=sid)
    assert costs[0][1:] == (D("30.00"), D("0.00")) and costs[1][1:] == (D("30.00"), D("10.00"))
    assert q(owner_engine, "SELECT lost_quantity FROM order_items i JOIN orders o ON o.id = i.order_id "
                           "WHERE o.external_order_id = 'CMD-1002' AND o.store_id = :s", s=sid)[0][0] == 0
    cod = q(owner_engine, "SELECT collected_amount, withheld_fees FROM order_cod WHERE store_id = :s "
                          "ORDER BY collected_amount NULLS LAST", s=sid)
    assert cod[0] == (D("249.00"), D("35.00"))
    assert q(owner_engine, "SELECT count(*), sum(amount) FROM ad_spend WHERE store_id = :s", s=sid)[0] == (
        2, D("230.00"))
    assert q(owner_engine, "SELECT sum(allocated_amount) FROM settlement_allocations WHERE store_id = :s",
             s=sid)[0][0] == D("150.00")
    hist = client.get(f"/api/v1/stores/{sid}/imports", headers=store["h"]).json()
    assert len(hist) == 6 and all(b["state"] == "COMMITTED" for b in hist)


def test_reimport_is_idempotent(client, store, owner_engine):
    full_flow(client, store)
    sid = store["id"]

    def snapshot():
        return [q(owner_engine, f"SELECT count(*) FROM {t} WHERE store_id = :s", s=sid)[0][0]
                for t in ("orders", "order_items", "order_status_events", "products", "carriers", "ad_spend",
                          "settlements", "settlement_allocations")]

    before = snapshot()
    prev, res = run(client, store, "ORDERS", tpl("commandes.csv"), ORDERS_MAP, FR)
    assert prev["summary"]["previously_imported_at"] is not None
    assert res["summary"]["create"] == 0 and res["summary"]["update"] == 0 and res["summary"]["unchanged"] == 3
    assert res["summary"]["no_change"] is True
    full_flow(client, store)
    assert snapshot() == before


def _orders_csv(rows: list[str], header="source;order_id;created_at;status;status_date;sku;quantity;unit_sale_price;"
                                       "refund_amount;shipping_charge"):
    return ("\n".join([header, *rows]) + "\n").encode()


MAP2 = {"source": "source", "order_id": "order_id", "created_at": "created_at", "raw_status": "status",
        "status_event_at": "status_date", "sku": "sku", "quantity": "quantity", "unit_sale_price": "unit_sale_price",
        "refund_amount": "refund_amount", "shipping_charge": "shipping_charge"}


def test_status_update_without_duplication_and_stale_event(client, store, owner_engine):
    run(client, store, "ORDERS", _orders_csv(["b;A1;2026-12-01;Expédiée;2026-12-02 10:00;S;1;100;;0"]), MAP2)
    _, res = run(client, store, "ORDERS", _orders_csv(["b;A1;2026-12-01;Livrée;2026-12-03 10:00;S;1;100;0;0"]), MAP2)
    assert res["summary"]["update"] == 1
    rows = q(owner_engine, "SELECT status, refund_amount FROM orders WHERE store_id = :s", s=store["id"])
    assert rows == [("DELIVERED", D("0.00"))]
    # Événement plus ancien : ignoré
    prev, res = run(client, store, "ORDERS",
                    _orders_csv(["b;A1;2026-12-01;Expédiée;2026-12-02 12:00;S;1;100;0;0"]), MAP2)
    assert "STALE_EVENT" in prev["summary"]["issues_by_code"]
    assert q(owner_engine, "SELECT status FROM orders WHERE store_id = :s", s=store["id"]) == [("DELIVERED",)]
    assert q(owner_engine, "SELECT count(*) FROM order_status_events WHERE store_id = :s", s=store["id"])[0][0] == 2


def test_status_conflict_without_dates(client, store, owner_engine):
    m = {k: v for k, v in MAP2.items() if k != "status_event_at"}
    run(client, store, "ORDERS", _orders_csv(["b;A1;2026-12-01;Livrée;;S;1;100;0;0"]), m)
    prev, _ = run(client, store, "ORDERS", _orders_csv(["b;A1;2026-12-01;Refusée;;S;1;100;0;0"]), m)
    assert "STATUS_CONFLICT" in prev["summary"]["issues_by_code"]
    assert q(owner_engine, "SELECT status FROM orders WHERE store_id = :s", s=store["id"]) == [("DELIVERED",)]


def test_missing_column_and_empty_cell_never_erase(client, store, owner_engine):
    run(client, store, "ORDERS", _orders_csv(["b;A1;2026-12-01;Livrée;;S;1;100;20;15"]), MAP2)
    # Colonne remboursement absente du mapping, cellule de livraison vide : rien n'est effacé
    m = {k: v for k, v in MAP2.items() if k != "refund_amount"}
    _, res = run(client, store, "ORDERS", _orders_csv(["b;A1;2026-12-01;Livrée;;S;1;100;;"]), m)
    assert res["summary"]["unchanged"] == 1
    assert q(owner_engine, "SELECT refund_amount, shipping_charge FROM orders WHERE store_id = :s",
             s=store["id"]) == [(D("20.00"), D("15.00"))]


def test_manual_override_protected_then_replaced(client, store, owner_engine):
    run(client, store, "ORDERS", _orders_csv(["b;A1;2026-12-01;Livrée;;S;1;100;0;0"]), MAP2)
    oid = q(owner_engine, "SELECT id FROM orders WHERE store_id = :s", s=store["id"])[0][0]
    with owner_engine.begin() as c:
        c.execute(text("UPDATE orders SET refund_amount = 30 WHERE id = :o"), {"o": oid})
        c.execute(text("INSERT INTO manual_overrides (id, store_id, entity_type, entity_id, field, updated_at) "
                       "VALUES (gen_random_uuid(), :s, 'order', :o, 'refund_amount', now())"),
                  {"s": store["id"], "o": oid})
    prev, _ = run(client, store, "ORDERS", _orders_csv(["b;A1;2026-12-01;Livrée;;S;1;100;0;0"]), MAP2)
    assert prev["summary"]["issues_by_code"].get("MANUAL_OVERRIDE_CONFLICT") == 1
    assert q(owner_engine, "SELECT refund_amount FROM orders WHERE id = :o", o=oid) == [(D("30.00"),)]
    run(client, store, "ORDERS", _orders_csv(["b;A1;2026-12-01;Livrée;;S;1;100;0;0"]), MAP2, replace_manual=True)
    assert q(owner_engine, "SELECT refund_amount FROM orders WHERE id = :o", o=oid) == [(D("0.00"),)]
    assert q(owner_engine, "SELECT count(*) FROM manual_overrides WHERE entity_id = :o", o=oid)[0][0] == 0


def test_errors_block_commit_unless_partial(client, store, owner_engine):
    data = _orders_csv([
        "b;OK1;2026-12-01;Livrée;;S;1;100;0;0",
        "b;BAD1;31/02/2026;Livrée;;S;1;100;0;0",       # date impossible
        "b;BAD2;2026-12-01;Livrée;;S;0;100;0;0",       # quantité nulle
        "b;BAD3;2026-12-01;Livrée;;S;1;100 €;0;0",     # autre devise
        "b;DUP;2026-12-01;Livrée;;S;1;100;0;0",
        "b;DUP;2026-12-01;Refusée;;S2;1;100;0;0",      # doublon contradictoire
        "b;UNK;2026-12-01;Retourné;;S;1;100;0;0",      # statut ambigu → inconnu (avertissement)
    ])
    prev, _ = run(client, store, "ORDERS", data, MAP2, commit=False)
    codes = prev["summary"]["issues_by_code"]
    for c in ("INVALID_DATE", "INVALID_QUANTITY", "INVALID_CURRENCY", "DUPLICATE_CONFLICT", "UNKNOWN_STATUS"):
        assert c in codes, codes
    assert prev["summary"]["unknown_statuses"] == {"Retourné": 1}
    r = client.post(f"/api/v1/stores/{store['id']}/imports/{prev['batch_id']}/commit", headers=store["h"],
                    json={"allow_partial": False})
    assert r.status_code == 409 and r.json()["error"]["code"] == "IMPORT_HAS_ERRORS"
    assert q(owner_engine, "SELECT count(*) FROM orders WHERE store_id = :s", s=store["id"])[0][0] == 0
    r = client.post(f"/api/v1/stores/{store['id']}/imports/{prev['batch_id']}/commit", headers=store["h"],
                    json={"allow_partial": True})
    assert r.status_code == 200
    assert sorted(x[0] for x in q(owner_engine, "SELECT external_order_id FROM orders WHERE store_id = :s",
                                  s=store["id"])) == ["OK1", "UNK"]
    assert q(owner_engine, "SELECT status FROM orders WHERE external_order_id = 'UNK'") == [("UNKNOWN",)]
    err = client.get(f"/api/v1/stores/{store['id']}/imports/{prev['batch_id']}/errors.csv", headers=store["h"])
    assert err.status_code == 200 and "INVALID_DATE" in err.text and "0612" not in err.text


def test_status_map_option(client, store, owner_engine):
    run(client, store, "ORDERS", _orders_csv(["b;R1;2026-12-01;Retourné;;S;1;100;;0"]), MAP2,
        {"status_map": {"Retourné": "REFUSED"}})
    assert q(owner_engine, "SELECT status FROM orders WHERE store_id = :s", s=store["id"]) == [("REFUSED",)]


def test_decimal_comma_requires_option(client, store):
    data = _orders_csv(["b;C1;2026-12-01;Livrée;;S;1;249,50;0;0"])
    prev, _ = run(client, store, "ORDERS", data, MAP2, commit=False)
    assert "INVALID_MONEY" in prev["summary"]["issues_by_code"]
    prev, _ = run(client, store, "ORDERS", data, MAP2, {"decimal_separator": ","}, commit=False)
    assert prev["summary"]["errors"] == 0


def test_encodings(client, store):
    text_ = "source;order_id;created_at;status;sku;quantity;unit_sale_price\nb;É1;2026-12-01;Livrée;S;1;10\n"
    m = {"source": "source", "order_id": "order_id", "created_at": "created_at", "raw_status": "status",
         "sku": "sku", "quantity": "quantity", "unit_sale_price": "unit_sale_price"}
    bom = b"\xef\xbb\xbf" + text_.encode()
    prev, _ = run(client, store, "ORDERS", bom, m, commit=False)
    assert prev["summary"]["errors"] == 0
    latin = text_.encode("latin-1")
    r = client.post(f"/api/v1/stores/{store['id']}/imports/preview", headers=store["h"],
                    data={"import_type": "ORDERS", "mapping": json.dumps(m)},
                    files={"file": ("f.csv", latin, "text/csv")})
    assert r.status_code == 422 and r.json()["error"]["code"] == "INVALID_ENCODING"
    prev, _ = run(client, store, "ORDERS", latin, m, {"encoding": "windows-1252"}, commit=False)
    assert prev["summary"]["errors"] == 0


def test_personal_data_refused(client, store):
    data = b"order_id;created_at;status;sku;quantity;price;Telephone client\n0612345678;2026-12-01;Livree;S;1;10;x\n"
    a = client.post(f"/api/v1/stores/{store['id']}/imports/analyze", headers=store["h"],
                    data={"import_type": "ORDERS"}, files={"file": ("f.csv", data, "text/csv")}).json()
    assert a["personal_columns"] == ["Telephone client"] and "Telephone client" not in a["samples"]
    m = {"order_id": "order_id", "created_at": "created_at", "raw_status": "status", "sku": "sku",
         "quantity": "quantity", "unit_sale_price": "price"}
    r = client.post(f"/api/v1/stores/{store['id']}/imports/preview", headers=store["h"],
                    data={"import_type": "ORDERS", "mapping": json.dumps({**m, "product_name": "Telephone client"})},
                    files={"file": ("f.csv", data, "text/csv")})
    assert r.json()["error"]["code"] == "PERSONAL_DATA_COLUMN"
    prev, _ = run(client, store, "ORDERS", data, m, commit=False)
    assert "PII_IN_IDENTIFIER" in prev["summary"]["issues_by_code"]


def test_invalid_files(client, store):
    def up(data, name="f.csv"):
        return client.post(f"/api/v1/stores/{store['id']}/imports/analyze", headers=store["h"],
                           data={"import_type": "ORDERS"}, files={"file": (name, data, "text/csv")})
    assert up(b"PK\x03\x04zip").json()["error"]["code"] == "INVALID_FILE"
    assert up(b"a;b\n1;2\n", "f.xlsx").json()["error"]["code"] == "INVALID_FILE"
    assert up(b"").json()["error"]["code"] == "EMPTY_FILE"
    assert up(b"a;b\n").json()["error"]["code"] == "NO_ROWS"
    big = b"a;b\n" + b"1;2\n" * (21 * 1024 * 1024 // 4)
    r = up(big)
    assert r.status_code == 413


def test_delivery_unmatched_and_ambiguous(client, store, owner_engine):
    run(client, store, "ORDERS", _orders_csv(
        ["b;A1;2026-12-01;Expédiée;;S;1;100;;0", "b;A2;2026-12-01;Expédiée;;S;1;100;;0"]), MAP2)
    with owner_engine.begin() as c:
        c.execute(text("UPDATE orders SET tracking_id = 'T-SAME' WHERE store_id = :s"), {"s": store["id"]})
    data = b"tracking_id;status;outbound_fee\nT-SAME;Livree;30\nT-NONE;Livree;30\n"
    prev, _ = run(client, store, "DELIVERY", data,
                  {"tracking_id": "tracking_id", "raw_status": "status", "outbound_fee": "outbound_fee"},
                  commit=False)
    codes = prev["summary"]["issues_by_code"]
    assert codes.get("AMBIGUOUS_TRACKING") == 1 and codes.get("UNMATCHED_ORDER") == 1


def test_delivery_fees_combined(client, store, owner_engine):
    run(client, store, "ORDERS", _orders_csv(["b;A1;2026-12-01;Expédiée;;S;1;100;;0"]), MAP2)
    data = b"source;order_id;status;outbound_fee\nb;A1;Refusee;40\n"
    run(client, store, "DELIVERY", data, {"source": "source", "order_id": "order_id", "raw_status": "status",
                                          "outbound_fee": "outbound_fee"}, {"fees_combined": True})
    assert q(owner_engine, "SELECT outbound_fee, return_fee FROM order_costs WHERE store_id = :s",
             s=store["id"]) == [(D("40.00"), D("0.00"))]


def test_ads_overlap_and_coverage_invalidation(client, store, owner_engine):
    m = {"spend_date": "date", "channel": "channel", "campaign_key": "campaign", "amount": "amount",
         "sku": "sku"}
    run(client, store, "PRODUCTS", b"sku;unit_cost\nS;10\n", None)
    prev, _ = run(client, store, "AD_SPEND", b"date;channel;campaign;amount;sku\n2026-12-01;Meta;c;100;\n"
                                             b"2026-12-01;Meta;c;60;S\n", m, commit=False)
    assert prev["summary"]["issues_by_code"].get("AGGREGATE_DETAIL_OVERLAP") == 2
    run(client, store, "AD_SPEND", b"date;channel;campaign;amount;sku\n2026-12-01;facebook;c;100;\n", m)
    with owner_engine.begin() as c:
        c.execute(text("INSERT INTO ad_coverage (id, store_id, start_date, end_date, coverage_status, confirmed_at) "
                       "VALUES (gen_random_uuid(), :s, '2026-12-01', '2026-12-31', 'CONFIRMED_COMPLETE', now())"),
                  {"s": store["id"]})
    prev, _ = run(client, store, "AD_SPEND", b"date;channel;campaign;amount;sku\n2026-12-02;Meta;c;10;S\n", m,
                  commit=False)
    assert "AGGREGATE_DETAIL_OVERLAP" not in prev["summary"]["issues_by_code"]
    _, res = run(client, store, "AD_SPEND", b"date;channel;campaign;amount;sku\n2026-12-01;Meta;c;120;\n", m)
    assert res["summary"]["update"] == 1 and res["summary"]["coverage_invalidated"]
    assert q(owner_engine, "SELECT invalidated_at IS NOT NULL FROM ad_coverage WHERE store_id = :s",
             s=store["id"]) == [(True,)]


def test_settlements_duplicates_and_excess_allocation(client, store, owner_engine):
    run(client, store, "ORDERS", _orders_csv(["b;A1;2026-12-01;Livrée;;S;1;300;0;0",
                                              "b;A2;2026-12-01;Livrée;;S;1;300;0;0"]), MAP2)
    sm = {"carrier": "carrier", "settlement_ref": "ref", "settlement_date": "date", "received_amount": "amount"}
    run(client, store, "SETTLEMENTS", b"carrier;ref;date;amount\nX;V1;2026-12-10;400\n", sm)
    _, res = run(client, store, "SETTLEMENTS", b"carrier;ref;date;amount\nX;V1;2026-12-10;400\n", sm)
    assert res["summary"]["unchanged"] == 1
    prev, _ = run(client, store, "SETTLEMENTS", b"carrier;ref;date;amount\nX;V1;2026-12-10;450\n", sm, commit=False)
    assert prev["summary"]["issues_by_code"].get("DUPLICATE_CONFLICT") == 1
    am = {"carrier": "carrier", "settlement_ref": "ref", "source": "source", "order_id": "order_id",
          "allocated_amount": "amount"}
    data = b"carrier;ref;source;order_id;amount\nX;V1;b;A1;250\nX;V1;b;A2;200\n"
    prev, _ = run(client, store, "SETTLEMENT_ALLOCATIONS", data, am, commit=False)
    assert prev["summary"]["issues_by_code"].get("ALLOCATION_EXCEEDS_SETTLEMENT") == 1
    run(client, store, "SETTLEMENT_ALLOCATIONS", data, am, allow_partial=True)
    total = q(owner_engine, "SELECT sum(allocated_amount) FROM settlement_allocations WHERE store_id = :s",
              s=store["id"])[0][0]
    assert total == D("250.00")  # 150 restent non alloués et visibles
    _, res = run(client, store, "SETTLEMENT_ALLOCATIONS", b"carrier;ref;source;order_id;amount\nX;V1;b;A1;250\n", am)
    assert res["summary"]["unchanged"] == 1


def test_cross_tenant_imports(client, store, auth_header):
    prev, _ = run(client, store, "ORDERS", _orders_csv(["b;A1;2026-12-01;Livrée;;S;1;100;0;0"]), MAP2, commit=False)
    hb = auth_header(uuid.uuid4())
    sb = client.post("/api/v1/stores", json={"name": "B"}, headers=hb).json()["id"]
    bid = prev["batch_id"]
    assert client.post(f"/api/v1/stores/{store['id']}/imports/{bid}/commit", headers=hb, json={}).status_code == 404
    assert client.post(f"/api/v1/stores/{sb}/imports/{bid}/commit", headers=hb, json={}).status_code == 404
    assert client.get(f"/api/v1/stores/{sb}/imports/{bid}/errors.csv", headers=hb).status_code == 404
    assert client.get(f"/api/v1/stores/{sb}/imports", headers=hb).json() == []


def test_expired_draft(client, store, owner_engine):
    prev, _ = run(client, store, "ORDERS", _orders_csv(["b;A1;2026-12-01;Livrée;;S;1;100;0;0"]), MAP2, commit=False)
    with owner_engine.begin() as c:
        c.execute(text("UPDATE import_batches SET expires_at = :t WHERE id = :b"),
                  {"t": datetime.now(UTC) - timedelta(minutes=1), "b": prev["batch_id"]})
    r = client.post(f"/api/v1/stores/{store['id']}/imports/{prev['batch_id']}/commit", headers=store["h"], json={})
    assert r.status_code == 410
    assert q(owner_engine, "SELECT count(*) FROM import_staged_groups WHERE batch_id = :b",
             b=prev["batch_id"])[0][0] == 0


def test_staged_groups_contain_no_unmapped_columns(client, store, owner_engine):
    data = b"order_id;created_at;status;sku;quantity;price;Adresse\nA1;2026-12-01;Livree;S;1;10;12 rue secrete\n"
    m = {"order_id": "order_id", "created_at": "created_at", "raw_status": "status", "sku": "sku",
         "quantity": "quantity", "unit_sale_price": "price"}
    prev, _ = run(client, store, "ORDERS", data, m, commit=False)
    payloads = q(owner_engine, "SELECT payload::text FROM import_staged_groups WHERE batch_id = :b",
                 b=prev["batch_id"])
    assert payloads and all("secrete" not in p[0] for p in payloads)


def test_performance_10k_rows(client, store):
    rows = [f"b;P{i:05};2026-12-{(i % 28) + 1:02};Livrée;;SKU{i % 50};1;199;0;0" for i in range(10_000)]
    data = _orders_csv(rows)
    t0 = time.perf_counter()
    prev, res = run(client, store, "ORDERS", data, MAP2)
    t1 = time.perf_counter()
    _, res2 = run(client, store, "ORDERS", data, MAP2)
    t2 = time.perf_counter()
    print(f"\n[perf] import 10 000 commandes : {t1 - t0:.1f} s ; réimport à l'identique : {t2 - t1:.1f} s")
    assert res["summary"]["create"] == 10_000 and res2["summary"]["unchanged"] == 10_000
    assert t1 - t0 < 60 and t2 - t1 < 60
