"""Vérification cryptographique des JWT émis par Supabase Auth / GoTrue.

- HS256 avec secret partagé (GoTrue local, projets Supabase « legacy »)
- ES256/RS256 via JWKS (clés de signature asymétriques Supabase)
Contrôles : signature, exp, iss, aud, sub (UUID), rôle « authenticated ».
Aucune identité n'est jamais lue depuis un header arbitraire.
"""

import uuid
from dataclasses import dataclass
from functools import lru_cache

import jwt

from app.core.config import Settings, get_settings
from app.core.errors import ApiError

_ASYMMETRIC_ALGS = ["ES256", "RS256"]


@dataclass(frozen=True)
class AuthUser:
    id: uuid.UUID
    email: str | None


@lru_cache
def _jwks_client(url: str) -> jwt.PyJWKClient:
    return jwt.PyJWKClient(url, cache_keys=True, lifespan=600, timeout=5)


def _unauthenticated(message: str = "Session invalide ou expirée. Reconnectez-vous.") -> ApiError:
    return ApiError(401, "UNAUTHENTICATED", message)


def decode_access_token(token: str, settings: Settings | None = None) -> AuthUser:
    settings = settings or get_settings()
    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError as exc:
        raise _unauthenticated() from exc

    alg = header.get("alg")
    options = {"require": ["exp", "iat", "sub", "aud", "iss"]}
    common = {"audience": settings.auth_jwt_audience, "issuer": settings.auth_jwt_issuer, "options": options, "leeway": 10}
    try:
        if alg == "HS256" and settings.auth_jwt_secret:
            claims = jwt.decode(token, settings.auth_jwt_secret, algorithms=["HS256"], **common)
        elif alg in _ASYMMETRIC_ALGS and settings.auth_jwks_url:
            key = _jwks_client(settings.auth_jwks_url).get_signing_key_from_jwt(token)
            claims = jwt.decode(token, key.key, algorithms=_ASYMMETRIC_ALGS, **common)
        else:
            raise _unauthenticated()
    except jwt.ExpiredSignatureError as exc:
        raise _unauthenticated("Session expirée. Reconnectez-vous.") from exc
    except jwt.PyJWTError as exc:
        raise _unauthenticated() from exc

    if claims.get("role") != "authenticated":
        raise _unauthenticated()
    try:
        user_id = uuid.UUID(str(claims["sub"]))
    except ValueError as exc:
        raise _unauthenticated() from exc
    email = claims.get("email")
    return AuthUser(id=user_id, email=email if isinstance(email, str) else None)
