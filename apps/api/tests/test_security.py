"""Durcissement (étape 7) : en-têtes, CORS, tailles de requête, limitation de débit, entrées hostiles."""

import uuid

from test_analytics import make_store
from test_imports import run


def test_security_headers_and_no_store(client, auth_header):
    st = make_store(client, auth_header)
    r = client.get(f"/api/v1/stores/{st['id']}", headers=st["h"])
    for k, v in {"x-content-type-options": "nosniff", "x-frame-options": "DENY", "referrer-policy": "no-referrer",
                 "cache-control": "no-store"}.items():
        assert r.headers[k] == v, k
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
    assert r.headers["x-request-id"]
    assert client.get("/health").headers["x-frame-options"] == "DENY"


def test_cors_only_configured_origin(client):
    ok = client.options("/api/v1/me", headers={"Origin": "http://localhost:3000", "Access-Control-Request-Method": "GET",
                                                "Access-Control-Request-Headers": "authorization"})
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:3000"
    assert ok.headers.get("access-control-allow-credentials") is None
    bad = client.options("/api/v1/me", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"})
    assert "access-control-allow-origin" not in bad.headers
    assert "access-control-allow-origin" not in client.get("/health", headers={"Origin": "https://evil.example"}).headers


def test_json_body_size_limit(client, auth_header):
    st = make_store(client, auth_header)
    big = {"name": "x", "settings": {}, "pad": "a" * (1024 * 1024 + 10)}
    r = client.post("/api/v1/public/leads", json=big)
    assert r.status_code == 413 and r.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"
    r = client.patch(f"/api/v1/stores/{st['id']}", headers=st["h"], json=big)
    assert r.status_code == 413

    def chunks():  # sans Content-Length : compté à la lecture
        for _ in range(12):
            yield b"a" * (100 * 1024)

    r = client.post("/api/v1/public/leads", content=chunks(), headers={"Content-Type": "application/json"})
    assert r.status_code == 413


def test_upload_size_and_type(client, auth_header):
    st = make_store(client, auth_header)
    r = client.post(f"/api/v1/stores/{st['id']}/imports/analyze", headers=st["h"], data={"import_type": "ORDERS"},
                    files={"file": ("x.exe", b"MZ", "application/octet-stream")})
    assert r.status_code == 422 and r.json()["error"]["code"] == "INVALID_FILE"
    huge = b"a;b\n" * (22 * 1024 * 1024 // 4)
    r = client.post(f"/api/v1/stores/{st['id']}/imports/analyze", headers=st["h"], data={"import_type": "ORDERS"},
                    files={"file": ("x.csv", huge, "text/csv")})
    assert r.status_code == 413


def test_import_and_export_rate_limits(client, auth_header):
    st = make_store(client, auth_header)
    codes = [client.post(f"/api/v1/stores/{st['id']}/imports/analyze", headers=st["h"], data={"import_type": "PRODUCTS"},
                         files={"file": ("p.csv", b"sku;unit_cost\nA;1\n", "text/csv")}).status_code for _ in range(61)]
    assert codes[:60] == [200] * 60 and codes[60] == 429
    # Un autre utilisateur n'est pas affecté
    other = make_store(client, auth_header)
    assert client.post(f"/api/v1/stores/{other['id']}/imports/analyze", headers=other["h"],
                       data={"import_type": "PRODUCTS"},
                       files={"file": ("p.csv", b"sku;unit_cost\nA;1\n", "text/csv")}).status_code == 200
    ex = [client.get(f"/api/v1/stores/{st['id']}/exports/products.csv", headers=st["h"]).status_code for _ in range(61)]
    assert ex[60] == 429 and set(ex[:60]) == {200}


def test_hostile_inputs_are_inert(client, auth_header):
    st = make_store(client, auth_header)
    run(client, st, "PRODUCTS", "sku;unit_cost;name\nS1;10;<script>alert(1)</script>\n".encode(), None)
    # Recherche : paramètre lié, jamais concaténé dans le SQL
    for q in ("' OR 1=1 --", "%", "_", "\\", "S1'; DROP TABLE orders; --"):
        r = client.get(f"/api/v1/stores/{st['id']}/orders", headers=st["h"], params={"q": q})
        assert r.status_code == 200 and r.json()["total"] == 0, q
    p = client.get(f"/api/v1/stores/{st['id']}/products", headers=st["h"]).json()["items"][0]
    assert p["name"] == "<script>alert(1)</script>"  # stocké tel quel, échappé au rendu par React
    csv = client.get(f"/api/v1/stores/{st['id']}/exports/products.csv", headers=st["h"]).text
    assert "<script>" in csv and csv.count("'=") == 0


def test_identity_never_from_headers(client, auth_header):
    st = make_store(client, auth_header)
    for h in ({"X-User-Id": str(uuid.uuid4())}, {"Authorization": "Bearer "}, {"Authorization": "Basic abc"},
              {"Authorization": f"Bearer {'x' * 50}"}):
        assert client.get(f"/api/v1/stores/{st['id']}", headers=h).status_code == 401, h
