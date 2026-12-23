"""Chargement du jeu fictif dans une boutique de démonstration, par le pipeline d'import réel."""

import time
from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.domain.enums import AdCoverageStatus, ImportType
from app.domain.imports.fields import suggest_mapping
from app.models import (
    AdCoverage, AdSpend, AuditEvent, Carrier, ImportBatch, ImportErrorRow, ImportStagedGroup, ManualOverride, Order,
    OrderCod, OrderCosts, OrderItem, OrderStatusEvent, Product, Settlement, SettlementAllocation,
)
from app.services.analytics import coverage
from app.services.api_access import StoreAccessLike
from app.services.demo.generator import DEMO_SETTINGS, DemoFiles, generate
from app.services.imports import service as imports

ORDER = [ImportType.PRODUCTS, ImportType.ORDERS, ImportType.DELIVERY, ImportType.AD_SPEND,
         ImportType.SETTLEMENTS, ImportType.SETTLEMENT_ALLOCATIONS]

# Ordre de purge : enfants d'abord (les clés composites RESTRICT interdisent l'inverse).
PURGE = [SettlementAllocation, Settlement, OrderStatusEvent, OrderCod, OrderCosts, OrderItem, Order, AdSpend,
         AdCoverage, ManualOverride, ImportErrorRow, ImportStagedGroup, ImportBatch, Product, Carrier]


def today_in(tz: str) -> date:
    return datetime.now(ZoneInfo(tz)).date()


def load(db: Session, access: StoreAccessLike, anchor: date | None = None, *, files: DemoFiles | None = None,
         timings: dict[str, float] | None = None) -> dict[str, Any]:
    if not access.store.is_demo:
        raise ApiError(409, "NOT_DEMO", "Le jeu fictif ne peut être chargé que dans une boutique de démonstration.")
    anchor = anchor or today_in(access.store.timezone)
    files = files or generate(anchor)
    access.store.settings = {**(access.store.settings or {}), **DEMO_SETTINGS}
    db.flush()
    counts: dict[str, int] = {}
    for itype in ORDER:
        t0 = time.perf_counter()
        data = files.files[itype.value].encode()
        headers = data.split(b"\n", 1)[0].decode().split(";")
        prev = imports.preview(db, access, itype, "démo fictive", data, suggest_mapping(itype, headers),
                               {"delimiter": ";", "default_source": "boutique-demo"})
        res = imports.commit(db, access, prev["batch_id"], allow_partial=False, replace_manual=False)
        summary = res["summary"]
        if summary.get("groups_rejected") or summary.get("groups_rejected_at_parse"):
            raise RuntimeError(f"Jeu fictif invalide pour {itype.value} : {summary}")  # erreur de développement
        counts[itype.value] = summary.get("applied", 0)
        if timings is not None:
            timings[itype.value] = time.perf_counter() - t0
    # Jeu fictif : dépenses complètes jusqu'au jour d'ancrage inclus (aucune dépense fictive ce jour-là),
    # pour que la période par défaut « 30 derniers jours » soit entièrement couverte.
    coverage.confirm(db, access, files.start, files.anchor, AdCoverageStatus.CONFIRMED_COMPLETE)
    return {"start": files.start.isoformat(), "end": files.end.isoformat(), "imports": counts}


def purge(db: Session, access: StoreAccessLike, *, keep_audit: bool) -> None:
    """Efface toutes les données métier de la boutique courante (RLS : boutique courante uniquement)."""
    for model in PURGE:
        db.execute(delete(model).where(model.store_id == access.store_id))
    if not keep_audit:
        db.execute(delete(AuditEvent).where(AuditEvent.store_id == access.store_id))
    db.flush()
