"""Garde-fous HTTP : taille maximale des corps de requête et en-têtes de sécurité.

Middleware ASGI pur : le corps est compté au fil de la lecture, y compris sans Content-Length (transfert par blocs).
"""

import json
from typing import Any

from starlette.types import ASGIApp, Message, Receive, Scope, Send

MAX_JSON_BYTES = 1 * 1024 * 1024
MAX_UPLOAD_BYTES = 21 * 1024 * 1024  # 20 Mo de CSV + enveloppe multipart
UPLOAD_SUFFIXES = ("/imports/analyze", "/imports/preview")


def _error_body(limit: int) -> bytes:
    mb = limit // (1024 * 1024)
    return json.dumps({"error": {"code": "PAYLOAD_TOO_LARGE", "message": f"Requête trop volumineuse (max {mb} Mo).",
                                 "field_errors": [], "request_id": None}}).encode()


class BodySizeLimit:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] in ("GET", "HEAD", "OPTIONS"):
            await self.app(scope, receive, send)
            return
        limit = MAX_UPLOAD_BYTES if scope["path"].endswith(UPLOAD_SUFFIXES) else MAX_JSON_BYTES
        headers = dict(scope.get("headers") or [])
        declared = headers.get(b"content-length")
        if declared is not None and declared.isdigit() and int(declared) > limit:
            await _reject(send, limit)
            return
        # Lecture bornée puis rejeu : la limite s'applique même sans Content-Length (transfert par blocs).
        chunks: list[bytes] = []
        seen = 0
        while True:
            msg = await receive()
            if msg["type"] == "http.disconnect":
                return
            body = msg.get("body", b"")
            seen += len(body)
            if seen > limit:
                await _reject(send, limit)
                return
            chunks.append(body)
            if not msg.get("more_body", False):
                break
        replayed = False

        async def replay() -> Message:
            nonlocal replayed
            if not replayed:
                replayed = True
                return {"type": "http.request", "body": b"".join(chunks), "more_body": False}
            return await receive()

        await self.app(scope, replay, send)


async def _reject(send: Send, limit: int) -> None:
    body = _error_body(limit)
    await send({"type": "http.response.start", "status": 413,
                "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]})
    await send({"type": "http.response.body", "body": body})


def security_headers(path: str, existing: Any, production: bool) -> dict[str, str]:
    h = {
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
        "X-Frame-Options": "DENY",
        "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
        "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    }
    # Données privées : jamais en cache partagé ni navigateur, sauf si la route a fixé sa politique (démo publique).
    if path.startswith("/api/") and "cache-control" not in existing:
        h["Cache-Control"] = "no-store"
    if production:
        h["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return h
