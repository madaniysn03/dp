import json
import uuid
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field

from app.api.deps import StoreRead, StoreWrite, UserDb
from app.core.config import REPO_ROOT
from app.core.csv_export import to_csv
from app.core.errors import ApiError, not_found
from app.core.rate_limit import imports_limiter
from app.domain.enums import ImportType
from app.domain.imports.parsing import MAX_BYTES_DEFAULT
from app.services.imports import service

router = APIRouter(tags=["imports"])

TEMPLATES = {
    ImportType.ORDERS: "commandes.csv",
    ImportType.PRODUCTS: "couts_produits.csv",
    ImportType.DELIVERY: "livraison.csv",
    ImportType.AD_SPEND: "depenses_publicitaires.csv",
    ImportType.SETTLEMENTS: "versements.csv",
    ImportType.SETTLEMENT_ALLOCATIONS: "allocations_versements.csv",
}
TEMPLATE_DIR = REPO_ROOT / "fixtures" / "csv_templates"


async def _read_upload(file: UploadFile) -> bytes:
    name = (file.filename or "").lower()
    if not name.endswith((".csv", ".txt")):
        raise ApiError(422, "INVALID_FILE", "Seuls les fichiers .csv sont acceptés.")
    data = await file.read(MAX_BYTES_DEFAULT + 1)
    if len(data) > MAX_BYTES_DEFAULT:
        raise ApiError(413, "FILE_TOO_LARGE", "Fichier trop volumineux (max 20 Mo). Découpez-le par période.")
    return data


def _json_form(value: str | None, name: str) -> dict[str, Any]:
    if not value:
        return {}
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError as e:
        raise ApiError(422, "VALIDATION_ERROR", f"{name} invalide.") from e
    if not isinstance(parsed, dict):
        raise ApiError(422, "VALIDATION_ERROR", f"{name} invalide.")
    return parsed


@router.get("/import-templates/{import_type}.csv", response_class=FileResponse)
def template(import_type: ImportType) -> FileResponse:
    path: Path = TEMPLATE_DIR / TEMPLATES[import_type]
    if not path.exists():
        raise not_found("Modèle introuvable.")
    return FileResponse(path, media_type="text/csv; charset=utf-8", filename=TEMPLATES[import_type])


def _limit_imports(access: StoreWrite) -> None:
    imports_limiter.hit(str(access.user.id))


ImportQuota = Annotated[None, Depends(_limit_imports)]


@router.post("/stores/{store_id}/imports/analyze")
async def analyze(access: StoreWrite, _q: ImportQuota, import_type: Annotated[ImportType, Form()],
                  file: Annotated[UploadFile, File()], encoding: Annotated[str | None, Form()] = None,
                  delimiter: Annotated[str | None, Form()] = None) -> dict[str, Any]:
    """Lit l'en-tête et propose un mapping. Rien n'est stocké."""
    data = await _read_upload(file)
    return service.analyze(import_type, data, encoding or None, delimiter or None)


@router.post("/stores/{store_id}/imports/preview")
async def preview(access: StoreWrite, _q: ImportQuota, db: UserDb, import_type: Annotated[ImportType, Form()],
                  file: Annotated[UploadFile, File()], mapping: Annotated[str, Form()],
                  options: Annotated[str | None, Form()] = None,
                  source: Annotated[str, Form(max_length=60)] = "csv") -> dict[str, Any]:
    """Crée un brouillon d'import (expire après 1 h) : données normalisées sans PII + aperçu."""
    data = await _read_upload(file)
    m = _json_form(mapping, "mapping")
    if not all(isinstance(k, str) and isinstance(v, str) for k, v in m.items()):
        raise ApiError(422, "VALIDATION_ERROR", "mapping invalide.")
    return service.preview(db, access, import_type, source, data, m, _json_form(options, "options"))


class CommitIn(BaseModel):
    allow_partial: bool = Field(False, description="Importer uniquement les groupes valides.")
    replace_manual: bool = Field(False, description="Remplacer les corrections manuelles par le fichier.")


@router.post("/stores/{store_id}/imports/{batch_id}/commit")
def commit(access: StoreWrite, _q: ImportQuota, db: UserDb, batch_id: uuid.UUID, body: CommitIn) -> dict[str, Any]:
    return service.commit(db, access, batch_id, allow_partial=body.allow_partial, replace_manual=body.replace_manual)


@router.post("/stores/{store_id}/imports/{batch_id}/cancel")
def cancel(access: StoreWrite, db: UserDb, batch_id: uuid.UUID) -> dict[str, Any]:
    return service.cancel(db, access, batch_id)


@router.get("/stores/{store_id}/imports")
def list_imports(access: StoreRead, db: UserDb,
                 limit: Annotated[int, Query(ge=1, le=200)] = 50) -> list[dict[str, Any]]:
    return service.list_batches(db, access, limit)


@router.get("/stores/{store_id}/imports/{batch_id}")
def get_import(access: StoreRead, db: UserDb, batch_id: uuid.UUID) -> dict[str, Any]:
    return service.get_batch(db, access, batch_id)


@router.get("/stores/{store_id}/imports/{batch_id}/errors.csv")
def errors_csv(access: StoreRead, db: UserDb, batch_id: uuid.UUID) -> Response:
    rows = service.errors_rows(db, access, batch_id)
    body = to_csv(
        ["ligne", "entite", "gravite", "code", "champ", "message"],
        [(r.line_index, r.group_key, "erreur" if r.severity == "ERROR" else "avertissement", r.error_code,
          r.field_name, r.safe_message) for r in rows],
    )
    return Response(body, media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="erreurs-import-{batch_id}.csv"'})
