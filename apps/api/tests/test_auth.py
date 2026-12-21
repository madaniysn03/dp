import time
import uuid

import jwt
import pytest


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/health/ready").json() == {"status": "ready"}


def test_missing_token_is_401_structured(client):
    r = client.get("/api/v1/me")
    assert r.status_code == 401
    body = r.json()["error"]
    assert body["code"] == "UNAUTHENTICATED"
    assert body["request_id"]
    assert "Traceback" not in r.text


@pytest.mark.parametrize(
    "overrides",
    [
        {"exp": int(time.time()) - 120},
        {"aud": "other"},
        {"iss": "https://evil.example"},
        {"role": "anon"},
        {"role": "service_role"},
        {"sub": "not-a-uuid"},
        {"sub": None},
    ],
    ids=["expired", "audience", "issuer", "anon", "service_role", "bad_sub", "no_sub"],
)
def test_invalid_claims_rejected(client, auth_header, overrides):
    r = client.get("/api/v1/me", headers=auth_header(**overrides))
    assert r.status_code == 401


def test_wrong_signature_rejected(client, settings):
    now = int(time.time())
    forged = jwt.encode(
        {"sub": str(uuid.uuid4()), "aud": settings.auth_jwt_audience, "iss": settings.auth_jwt_issuer,
         "role": "authenticated", "iat": now, "exp": now + 600},
        "x" * 48, algorithm="HS256",
    )
    assert client.get("/api/v1/me", headers={"Authorization": f"Bearer {forged}"}).status_code == 401


def test_alg_none_rejected(client, settings):
    now = int(time.time())
    unsigned = jwt.encode(
        {"sub": str(uuid.uuid4()), "aud": settings.auth_jwt_audience, "iss": settings.auth_jwt_issuer,
         "role": "authenticated", "iat": now, "exp": now + 600},
        None, algorithm="none",
    )
    assert client.get("/api/v1/me", headers={"Authorization": f"Bearer {unsigned}"}).status_code == 401


def test_identity_header_is_ignored(client):
    r = client.get("/api/v1/me", headers={"X-User-Id": str(uuid.uuid4())})
    assert r.status_code == 401


def test_valid_token_me(client, auth_header):
    uid = uuid.uuid4()
    r = client.get("/api/v1/me", headers=auth_header(uid))
    assert r.status_code == 200
    assert r.json()["user_id"] == str(uid)
    assert r.json()["stores"] == []


def test_csv_injection_neutralized():
    from decimal import Decimal

    from app.core.csv_export import safe_cell, to_csv

    assert safe_cell("=HYPERLINK(\"x\")") == "'=HYPERLINK(\"x\")"
    assert safe_cell("+33") == "'+33" and safe_cell("@SUM") == "'@SUM" and safe_cell("\tx") == "'\tx"
    assert safe_cell("-cmd") == "'-cmd"
    assert safe_cell(Decimal("-125.00")) == "-125.00" and safe_cell(-3) == "-3"
    assert safe_cell(None) == "" and safe_cell("ok") == "ok"
    assert to_csv(["a"], [["=1+1"]]).splitlines()[1] == "'=1+1"
