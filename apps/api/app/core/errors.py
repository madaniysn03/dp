"""Erreurs structurées : {code, message, field_errors, request_id}. Jamais de stack trace."""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.logging import request_id_var

logger = logging.getLogger("app.errors")


class ApiError(Exception):
    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        field_errors: list[dict] | None = None,
    ) -> None:
        self.status_code = status_code
        self.code = code
        self.message = message
        self.field_errors = field_errors or []


def not_found(message: str = "Ressource introuvable.") -> ApiError:
    # 404 aussi pour une ressource d'un autre espace : ne révèle pas son existence.
    return ApiError(404, "NOT_FOUND", message)


def _body(code: str, message: str, field_errors: list[dict] | None = None) -> dict:
    return {
        "error": {
            "code": code,
            "message": message,
            "field_errors": field_errors or [],
            "request_id": request_id_var.get(),
        }
    }


_HTTP_CODES = {
    400: ("BAD_REQUEST", "Requête invalide."),
    401: ("UNAUTHENTICATED", "Authentification requise."),
    403: ("FORBIDDEN", "Accès refusé."),
    404: ("NOT_FOUND", "Ressource introuvable."),
    405: ("METHOD_NOT_ALLOWED", "Méthode non autorisée."),
    413: ("PAYLOAD_TOO_LARGE", "Contenu trop volumineux."),
    429: ("RATE_LIMITED", "Trop de requêtes, réessayez plus tard."),
}


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api_error(_: Request, exc: ApiError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content=_body(exc.code, exc.message, exc.field_errors))

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        code, message = _HTTP_CODES.get(exc.status_code, ("HTTP_ERROR", "Erreur."))
        return JSONResponse(status_code=exc.status_code, content=_body(code, message), headers=getattr(exc, "headers", None))

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        fields = [
            {"field": ".".join(str(p) for p in err.get("loc", []) if p not in ("body", "query", "path")),
             "code": err.get("type", "invalid"),
             "message": err.get("msg", "Valeur invalide.")}
            for err in exc.errors()
        ]
        return JSONResponse(status_code=422, content=_body("VALIDATION_ERROR", "Données invalides.", fields))

    @app.exception_handler(Exception)
    async def _unhandled(_: Request, exc: Exception) -> JSONResponse:
        logger.error("unhandled_error", exc_info=exc)
        return JSONResponse(status_code=500, content=_body("INTERNAL_ERROR", "Erreur interne. Réessayez ou contactez le support."))
