"""Parcours réel avec GoTrue local : création du compte pilote, connexion, appel API."""

import secrets
import uuid

import httpx
import pytest

from app.cli import create_pilot_user


@pytest.fixture(scope="module")
def auth_url(settings):
    try:
        httpx.get(f"{settings.auth_admin_url}/health", timeout=2).raise_for_status()
    except httpx.HTTPError:
        pytest.skip("Service d'authentification local indisponible (docker compose up -d).")
    return settings.auth_admin_url


@pytest.mark.live_auth
def test_pilot_user_login_and_me(client, auth_url, capsys):
    email = f"pilote-{uuid.uuid4().hex[:8]}@example.test"
    password = secrets.token_urlsafe(16)
    create_pilot_user(email, password)
    assert "Compte pilote créé" in capsys.readouterr().out

    # Inscription publique désactivée (décision D2)
    r = httpx.post(f"{auth_url}/signup", json={"email": f"x{email}", "password": password}, timeout=5)
    assert r.status_code >= 400

    r = httpx.post(f"{auth_url}/token?grant_type=password", json={"email": email, "password": password}, timeout=5)
    assert r.status_code == 200, r.text
    token = r.json()["access_token"]
    me = client.get("/api/v1/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == email

    bad = httpx.post(f"{auth_url}/token?grant_type=password", json={"email": email, "password": "wrong-password"},
                     timeout=5)
    assert bad.status_code == 400
