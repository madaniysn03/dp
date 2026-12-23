import logging
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.errors import install_error_handlers
from app.core.limits import BodySizeLimit, security_headers
from app.core.logging import configure_logging, log_event, request_id_var
from app.db.session import get_engine

logger = logging.getLogger("app.http")


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging()
    app = FastAPI(
        title="COD Profit Tracker API",
        version="0.1.0",
        description="API de rentabilité COD. Montants en MAD sous forme de chaînes décimales.",
        docs_url=None if settings.is_production else "/docs",
        redoc_url=None,
    )
    install_error_handlers(app)
    # Sous CORS (ajouté avant) : un refus 413 garde ses en-têtes CORS et reste lisible par le navigateur.
    app.add_middleware(BodySizeLimit)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=False,  # authentification par jeton Bearer, pas de cookie
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
        max_age=600,
    )

    @app.middleware("http")
    async def request_context(request: Request, call_next):  # type: ignore[no-untyped-def]
        incoming = request.headers.get("x-request-id", "")
        rid = incoming if incoming.isalnum() and len(incoming) <= 64 else uuid.uuid4().hex
        token = request_id_var.set(rid)
        start = time.perf_counter()
        try:
            response = await call_next(request)
        finally:
            request_id_var.reset(token)
        duration_ms = round((time.perf_counter() - start) * 1000, 1)
        response.headers["X-Request-ID"] = rid
        for k, v in security_headers(request.url.path, response.headers, settings.is_production).items():
            response.headers[k] = v
        request_id_var.set(rid)
        # Chemin sans query string : aucune donnée de filtre ou de PII dans les logs.
        log_event(logger, "request", method=request.method, path=request.url.path,
                  status=response.status_code, duration_ms=duration_ms)
        return response

    @app.get("/health", tags=["health"])
    def health() -> dict:
        return {"status": "ok"}

    @app.get("/health/ready", tags=["health"])
    def ready() -> dict:
        with get_engine().connect() as conn:
            conn.execute(text("SELECT 1"))
        return {"status": "ready"}

    app.include_router(api_router)
    return app


app = create_app()
