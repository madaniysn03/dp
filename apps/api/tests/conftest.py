"""Tests d'intégration sur PostgreSQL réel (base cod_test du conteneur docker-compose).

- Migrations appliquées avec le rôle propriétaire.
- L'API s'exécute avec le rôle applicatif soumis à la RLS (comme en production).
- Les JWT de test sont signés HS256 avec AUTH_JWT_SECRET, exactement comme GoTrue local.
"""

import os
import time
import uuid
from pathlib import Path

import pytest
from dotenv_shim import load_env

ROOT = Path(__file__).resolve().parents[3]
env = load_env(ROOT / ".env")


def _to_test_db(url: str) -> str:
    base, _, _ = url.rpartition("/")
    return f"{base}/cod_test"


os.environ["DATABASE_URL"] = _to_test_db(env["DATABASE_URL"])
os.environ["DATABASE_OWNER_URL"] = _to_test_db(env["DATABASE_OWNER_URL"])

import jwt  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.models import Base  # noqa: E402


@pytest.fixture(scope="session")
def settings():
    get_settings.cache_clear()
    return get_settings()


@pytest.fixture(scope="session")
def owner_engine(settings):
    cfg = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    cfg.set_main_option("script_location", str(Path(__file__).resolve().parents[1] / "alembic"))
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    engine = create_engine(settings.database_owner_url)
    yield engine
    engine.dispose()


@pytest.fixture(autouse=True)
def clean_db(owner_engine):
    from app.core.rate_limit import ALL_LIMITERS

    for limiter in ALL_LIMITERS:
        limiter.reset()
    yield
    tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
    with owner_engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {tables} CASCADE"))


@pytest.fixture(scope="session")
def app_engine(settings, owner_engine):
    from app.db.session import get_engine

    return get_engine()


@pytest.fixture
def client(owner_engine):
    from app.main import app

    with TestClient(app) as c:
        yield c


def make_token(settings, user_id: uuid.UUID | None = None, **overrides) -> str:
    now = int(time.time())
    claims = {
        "sub": str(user_id or uuid.uuid4()),
        "aud": settings.auth_jwt_audience,
        "iss": settings.auth_jwt_issuer,
        "role": "authenticated",
        "email": "pilote@example.test",
        "iat": now,
        "exp": now + 600,
    }
    claims.update(overrides)
    claims = {k: v for k, v in claims.items() if v is not None}
    return jwt.encode(claims, settings.auth_jwt_secret, algorithm="HS256")


@pytest.fixture
def auth_header(settings):
    def _make(user_id: uuid.UUID | None = None, **overrides) -> dict[str, str]:
        return {"Authorization": f"Bearer {make_token(settings, user_id, **overrides)}"}

    return _make
