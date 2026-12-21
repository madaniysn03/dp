"""Orchestration des imports : analyse, aperçu (brouillon expirant), validation transactionnelle."""

import hashlib
import logging
import time
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import StoreAccess
from app.core.errors import ApiError, not_found
from app.core.logging import log_event, request_id_var
from app.domain.enums import ImportState, ImportType
from app.domain.imports.fields import SPECS, looks_personal, suggest_mapping
from app.domain.imports.normalize import Group, ImportOptions, MappingError, RowIssue, normalize
from app.domain.imports.parsing import CsvFileError, parse_csv
from app.models import AuditEvent, ImportBatch, ImportErrorRow, ImportStagedGroup
from app.services.imports.common import GroupPlan, PlanContext
from app.services.imports.planners import PLANNERS

logger = logging.getLogger("app.imports")
DRAFT_TTL = timedelta(hours=1)
MAX_ISSUES_STORED = 5000
PREVIEW_EXAMPLES = 20


def _parse(data: bytes, encoding: str | None, delimiter: str | None):  # type: ignore[no-untyped-def]
    try:
        return parse_csv(data, encoding=encoding, delimiter=delimiter)
    except CsvFileError as e:
        raise ApiError(422, e.code, str(e)) from e


def analyze(import_type: ImportType, data: bytes, encoding: str | None, delimiter: str | None) -> dict[str, Any]:
    """En-têtes, suggestions de mapping et échantillon (jamais stocké) des colonnes non personnelles."""
    parsed = _parse(data, encoding, delimiter)
    personal = [h for h in parsed.headers if h and looks_personal(h)]
    samples: dict[str, list[str]] = {}
    for i, h in enumerate(parsed.headers):
        if not h or h in personal:
            continue
        vals = [r[i].strip()[:40] for r in parsed.rows[:5] if i < len(r) and r[i].strip()][:3]
        samples[h] = vals
    return {
        "headers": parsed.headers,
        "personal_columns": personal,
        "row_count": parsed.row_count,
        "encoding": parsed.encoding,
        "delimiter": parsed.delimiter,
        "suggested_mapping": suggest_mapping(import_type, parsed.headers),
        "samples": samples,
        "fields": [
            {"name": f.name, "label": f.label, "kind": f.kind, "required": f.required, "help": f.help}
            for f in SPECS[import_type]
        ],
    }


def _ctx(db: Session, access: StoreAccess, batch_id: uuid.UUID | None, replace_manual: bool = False) -> PlanContext:
    return PlanContext(db=db, store_id=access.store_id, store_settings=dict(access.store.settings or {}),
                       batch_id=batch_id, actor_id=access.user.id, replace_manual=replace_manual)


def _summarize(rows_total: int, normalized_groups: int, rejected_parse: list[str], plans: list[GroupPlan],
               issues: list[RowIssue], unknown_statuses: dict[str, int], extra: dict[str, Any]) -> dict[str, Any]:
    counts = {"create": 0, "update": 0, "unchanged": 0, "rejected": 0}
    for p in plans:
        counts[p.action] += 1
    errors = [i for i in issues if i.severity == "ERROR"]
    warnings = [i for i in issues if i.severity == "WARNING"]
    by_code: dict[str, int] = {}
    for i in issues:
        by_code[i.code] = by_code.get(i.code, 0) + 1
    return {
        "rows_total": rows_total,
        "groups_total": normalized_groups + len(rejected_parse),
        "groups_valid": counts["create"] + counts["update"] + counts["unchanged"],
        "groups_rejected": len(rejected_parse) + counts["rejected"],
        "create": counts["create"],
        "update": counts["update"],
        "unchanged": counts["unchanged"],
        "errors": len(errors),
        "warnings": len(warnings),
        "issues_by_code": by_code,
        "unknown_statuses": unknown_statuses,
        "conflicts": sum(by_code.get(c, 0) for c in ("MANUAL_OVERRIDE_CONFLICT", "STATUS_CONFLICT", "STALE_EVENT")),
        **extra,
    }


def _extra(import_type: ImportType, ctx: PlanContext) -> dict[str, Any]:
    out: dict[str, Any] = {}
    if "products" in ctx.extra:
        out["products_created"] = ctx.extra["products"].created
    if "carriers" in ctx.extra:
        out["carriers_created"] = ctx.extra["carriers"].created
    if "coverage_invalidated" in ctx.extra:
        out["coverage_invalidated"] = ctx.extra["coverage_invalidated"]
    return out


def _issue_out(i: RowIssue) -> dict[str, Any]:
    return {"line": i.line_index, "group": i.group_key, "code": i.code, "field": i.field, "message": i.message,
            "severity": i.severity}


def _plan_examples(plans: list[GroupPlan]) -> list[dict[str, Any]]:
    out = []
    for action in ("create", "update", "rejected"):
        for p in [p for p in plans if p.action == action][:PREVIEW_EXAMPLES // 3 + 1]:
            out.append({"group": p.key, "action": p.action, "lines": p.lines[:5], "changes": p.changes})
    return out


def preview(db: Session, access: StoreAccess, import_type: ImportType, source: str, data: bytes,
            mapping: dict[str, str], options: dict[str, Any]) -> dict[str, Any]:
    started = time.perf_counter()
    parsed = _parse(data, options.get("encoding"), options.get("delimiter"))
    opts = ImportOptions(
        decimal_separator=options.get("decimal_separator", "."), date_format=options.get("date_format", "auto"),
        # Source des commandes quand le fichier n'a pas de colonne « source » (indépendante du libellé du lot).
        default_source=(options.get("default_source") or "boutique").strip()[:60] or "boutique",
        status_map=options.get("status_map") or {}, fees_combined=bool(options.get("fees_combined")),
        timezone=access.store.timezone,
    )
    try:
        nf = normalize(import_type, parsed, mapping, opts)
    except MappingError as e:
        raise ApiError(422, e.code, str(e), [{"field": e.field or "mapping", "code": e.code, "message": str(e)}]) from e

    checksum = hashlib.sha256(data).hexdigest()
    batch = ImportBatch(
        id=uuid.uuid4(), store_id=access.store_id, type=import_type.value, source=source[:60] or "csv",
        checksum=checksum, mapping=mapping, options={k: v for k, v in options.items() if k != "encoding"} | {
            "encoding": parsed.encoding, "delimiter": parsed.delimiter},
        state=ImportState.PREVIEWED.value, row_count=parsed.row_count, actor_id=access.user.id,
        expires_at=datetime.now(UTC) + DRAFT_TTL,
    )
    db.add(batch)
    db.flush()
    ctx = _ctx(db, access, batch.id)
    plans = PLANNERS[import_type.value](ctx, nf.groups)
    issues = nf.issues + [i for p in plans for i in p.issues]
    summary = _summarize(parsed.row_count, len(nf.groups), nf.rejected_groups, plans, issues, nf.unknown_statuses,
                         _extra(import_type, ctx))
    previous = db.execute(select(ImportBatch.id, ImportBatch.completed_at).where(
        ImportBatch.store_id == access.store_id, ImportBatch.checksum == checksum,
        ImportBatch.type == import_type.value, ImportBatch.state == ImportState.COMMITTED.value)
        .order_by(ImportBatch.completed_at.desc())).first()
    summary["previously_imported_at"] = previous[1].isoformat() if previous else None
    summary["groups_rejected_at_parse"] = len(nf.rejected_groups)
    summary["parse_errors"] = sum(1 for i in nf.issues if i.severity == "ERROR")
    summary["parse_warnings"] = sum(1 for i in nf.issues if i.severity == "WARNING")
    batch.summary = summary
    # Le plan ne doit rien écrire : on annule toute entité créée pendant la planification.
    for obj in list(db.new):
        if not isinstance(obj, ImportBatch):
            db.expunge(obj)
    db.add_all(ImportStagedGroup(id=uuid.uuid4(), store_id=access.store_id, batch_id=batch.id, position=i,
                                 group_key=g.key[:300], line_indexes=g.lines, payload=g.payload)
               for i, g in enumerate(nf.groups))
    _store_issues(db, access, batch.id, nf.issues, "PARSE")
    _store_issues(db, access, batch.id, [i for p in plans for i in p.issues], "PLAN")
    db.flush()
    log_event(logger, "import_preview", batch_id=str(batch.id), type=import_type.value, rows=parsed.row_count,
              groups=len(nf.groups), duration_ms=round((time.perf_counter() - started) * 1000))
    return {
        "batch_id": str(batch.id),
        "state": batch.state,
        "expires_at": batch.expires_at.isoformat() if batch.expires_at else None,
        "summary": summary,
        "issues": [_issue_out(i) for i in sorted(issues, key=lambda i: (i.severity != "ERROR", i.line_index or 0))[:100]],
        "examples": _plan_examples(plans),
    }


def _store_issues(db: Session, access: StoreAccess, batch_id: uuid.UUID, issues: list[RowIssue], stage: str) -> None:
    db.add_all(ImportErrorRow(id=uuid.uuid4(), store_id=access.store_id, batch_id=batch_id,
                              group_key=(i.group_key or "")[:200] or None, line_index=i.line_index,
                              severity=i.severity, error_code=i.code[:48], field_name=(i.field or "")[:80] or None,
                              safe_message=i.message[:500], stage=stage)
               for i in issues[:MAX_ISSUES_STORED])


def _load_batch(db: Session, access: StoreAccess, batch_id: uuid.UUID, *, lock: bool = False) -> ImportBatch:
    q = select(ImportBatch).where(ImportBatch.id == batch_id, ImportBatch.store_id == access.store_id)
    if lock:
        q = q.with_for_update()
    batch = db.execute(q).scalar_one_or_none()
    if batch is None:
        raise not_found("Import introuvable.")
    return batch


def commit(db: Session, access: StoreAccess, batch_id: uuid.UUID, *, allow_partial: bool,
           replace_manual: bool) -> dict[str, Any]:
    started = time.perf_counter()
    batch = _load_batch(db, access, batch_id, lock=True)
    if batch.state == ImportState.COMMITTED.value:
        raise ApiError(409, "ALREADY_COMMITTED", "Cet import a déjà été validé.")
    if batch.state != ImportState.PREVIEWED.value:
        raise ApiError(409, "INVALID_STATE", "Cet import ne peut plus être validé. Relancez l'aperçu.")
    if batch.expires_at and batch.expires_at < datetime.now(UTC):
        _expire(db, batch)
        db.commit()  # l'expiration (et la purge du staging) est conservée malgré l'erreur renvoyée
        raise ApiError(410, "DRAFT_EXPIRED", "L'aperçu a expiré (1 h). Déposez à nouveau le fichier.")

    staged = db.execute(select(ImportStagedGroup).where(ImportStagedGroup.batch_id == batch.id)
                        .order_by(ImportStagedGroup.position)).scalars().all()
    groups = [Group(s.group_key, list(s.line_indexes), s.payload) for s in staged]
    ctx = _ctx(db, access, batch.id, replace_manual)
    plans = PLANNERS[batch.type](ctx, groups)
    prev = batch.summary or {}
    parse_rejected = int(prev.get("groups_rejected_at_parse", 0))
    plan_rejected = [p for p in plans if p.action == "rejected"]
    parse_errors = db.execute(select(ImportErrorRow.id).where(
        ImportErrorRow.batch_id == batch.id, ImportErrorRow.stage == "PARSE",
        ImportErrorRow.severity == "ERROR").limit(1)).first() is not None
    if (plan_rejected or parse_errors) and not allow_partial:
        for obj in list(db.new):
            if not isinstance(obj, ImportBatch):
                db.expunge(obj)
        raise ApiError(409, "IMPORT_HAS_ERRORS",
                       "Le fichier contient des erreurs bloquantes. Corrigez-les ou importez uniquement les "
                       "groupes valides.")
    applied = 0
    try:
        for p in plans:
            if p.apply is not None:
                p.apply()
                applied += 1
        db.flush()
    except IntegrityError as e:
        raise ApiError(409, "CONCURRENT_CHANGE",
                       "Les données ont changé pendant l'import (doublon ou contrainte). Relancez l'aperçu.") from e

    issues = [i for p in plans for i in p.issues]
    db.execute(delete(ImportErrorRow).where(ImportErrorRow.batch_id == batch.id, ImportErrorRow.stage == "PLAN"))
    _store_issues(db, access, batch.id, issues, "PLAN")
    summary = _summarize(prev.get("rows_total", 0), len(groups), ["parse"] * parse_rejected, plans,
                         issues, prev.get("unknown_statuses", {}), _extra(ImportType(batch.type), ctx))
    summary["groups_rejected_at_parse"] = parse_rejected
    summary["errors"] += int(prev.get("parse_errors", 0))
    summary["warnings"] += int(prev.get("parse_warnings", 0))
    summary["parse_errors"] = prev.get("parse_errors", 0)
    summary["parse_warnings"] = prev.get("parse_warnings", 0)
    summary["applied"] = applied
    summary["no_change"] = applied == 0
    summary["previously_imported_at"] = prev.get("previously_imported_at")
    batch.summary = summary
    batch.state = ImportState.COMMITTED.value
    batch.completed_at = datetime.now(UTC)
    batch.options = {**(batch.options or {}), "allow_partial": allow_partial, "replace_manual": replace_manual}
    db.execute(delete(ImportStagedGroup).where(ImportStagedGroup.batch_id == batch.id))
    db.add(AuditEvent(store_id=access.store_id, actor_id=access.user.id, action="import.committed",
                      entity_type="import_batch", entity_id=batch.id,
                      changed_fields={"type": batch.type, "create": summary["create"], "update": summary["update"],
                                      "rejected": summary["groups_rejected"]},
                      request_id=request_id_var.get()))
    db.flush()
    log_event(logger, "import_commit", batch_id=str(batch.id), type=batch.type, applied=applied,
              duration_ms=round((time.perf_counter() - started) * 1000))
    return batch_out(batch)


def _expire(db: Session, batch: ImportBatch) -> None:
    batch.state = ImportState.EXPIRED.value
    db.execute(delete(ImportStagedGroup).where(ImportStagedGroup.batch_id == batch.id))


def cancel(db: Session, access: StoreAccess, batch_id: uuid.UUID) -> dict[str, Any]:
    batch = _load_batch(db, access, batch_id, lock=True)
    if batch.state != ImportState.PREVIEWED.value:
        raise ApiError(409, "INVALID_STATE", "Seul un aperçu non validé peut être abandonné.")
    batch.state = ImportState.CANCELLED.value
    db.execute(delete(ImportStagedGroup).where(ImportStagedGroup.batch_id == batch.id))
    return batch_out(batch)


def expire_stale_drafts(db: Session, access: StoreAccess) -> None:
    for b in db.execute(select(ImportBatch).where(
            ImportBatch.store_id == access.store_id, ImportBatch.state == ImportState.PREVIEWED.value,
            ImportBatch.expires_at < datetime.now(UTC))).scalars():
        _expire(db, b)


def batch_out(b: ImportBatch) -> dict[str, Any]:
    return {
        "id": str(b.id), "type": b.type, "source": b.source, "state": b.state, "row_count": b.row_count,
        "summary": b.summary, "mapping": b.mapping, "options": b.options, "checksum": b.checksum,
        "created_at": b.created_at.isoformat() if b.created_at else None,
        "completed_at": b.completed_at.isoformat() if b.completed_at else None,
        "expires_at": b.expires_at.isoformat() if b.expires_at else None,
    }


def list_batches(db: Session, access: StoreAccess, limit: int = 50) -> list[dict[str, Any]]:
    expire_stale_drafts(db, access)
    rows = db.execute(select(ImportBatch).where(ImportBatch.store_id == access.store_id)
                      .order_by(ImportBatch.created_at.desc()).limit(limit)).scalars()
    return [batch_out(b) for b in rows]


def get_batch(db: Session, access: StoreAccess, batch_id: uuid.UUID) -> dict[str, Any]:
    return batch_out(_load_batch(db, access, batch_id))


def errors_rows(db: Session, access: StoreAccess, batch_id: uuid.UUID) -> list[ImportErrorRow]:
    _load_batch(db, access, batch_id)
    return list(db.execute(select(ImportErrorRow).where(ImportErrorRow.batch_id == batch_id)
                           .order_by(ImportErrorRow.line_index.nulls_last(), ImportErrorRow.error_code)).scalars())
