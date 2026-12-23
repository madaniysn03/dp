"""Mesure de performance documentée (CDC §12) : jeu pilote de ~10 000 commandes, distribution du jeu de démo.

Exclu par défaut (long). Lancer : RUN_PERF=1 .venv/bin/pytest tests/test_perf.py -s
Écrit le résultat dans docs/performance.md.
"""

import os
import platform
import statistics
import time
import uuid
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models import Store
from app.services.demo import loader
from app.services.demo.generator import generate
from app.services.lifecycle import SYSTEM_USER, _Access

pytestmark = pytest.mark.skipif(not os.environ.get("RUN_PERF"), reason="mesure longue : RUN_PERF=1")

ANCHOR = date(2026, 12, 21)
RUNS = 15
P30 = "start=2026-11-21&end=2026-12-20"
P60 = "start=2026-10-22&end=2026-12-20"


def _pct(xs: list[float], p: float) -> float:
    xs = sorted(xs)
    k = max(0, min(len(xs) - 1, round(p * (len(xs) - 1))))
    return xs[k]


def test_pilot_10k(client, auth_header, owner_engine):
    h = auth_header(uuid.uuid4())
    sid = client.post("/api/v1/stores", json={"name": "Perf"}, headers=h).json()["id"]
    with owner_engine.begin() as c:
        c.execute(text("UPDATE stores SET is_demo = true WHERE id = :s"), {"s": sid})
    files = generate(ANCHOR, days=60, daily=(150, 183))
    timings: dict[str, float] = {}
    with Session(owner_engine) as db:
        store = db.get(Store, uuid.UUID(sid))
        res = loader.load(db, _Access(SYSTEM_USER, store), ANCHOR, files=files, timings=timings)
        db.commit()
    rows = {k: v.count("\n") - 1 for k, v in files.files.items()}

    base = f"/api/v1/stores/{sid}"
    cases = [
        ("Tableau de bord, 30 jours", f"{base}/dashboard?{P30}"),
        ("Tableau de bord, 60 jours (~10 000 commandes)", f"{base}/dashboard?{P60}"),
        ("Commandes, tri par contribution (page 1/50)", f"{base}/orders?{P60}&sort=contribution_asc"),
        ("Produits", f"{base}/products?{P60}"),
        ("Livraison : transporteurs", f"{base}/delivery/carriers?{P60}"),
        ("Livraison : file à traiter", f"{base}/delivery/queue?{P60}"),
        ("Trésorerie", f"{base}/cash?{P60}"),
        ("Export CSV commandes", f"{base}/exports/orders.csv?{P60}"),
    ]
    results = []
    for label, url in cases:
        assert client.get(url, headers=h).status_code == 200, url  # échauffement
        xs = []
        for _ in range(RUNS):
            t0 = time.perf_counter()
            r = client.get(url, headers=h)
            xs.append(time.perf_counter() - t0)
            assert r.status_code == 200
        results.append((label, statistics.median(xs), _pct(xs, 0.95)))
    orders = client.get(f"{base}/dashboard?{P60}", headers=h).json()["summary"]["orders_created"]

    lines = [
        "# Mesures de performance",
        "",
        f"Mesure du {date.today().isoformat()} — `RUN_PERF=1 .venv/bin/pytest tests/test_perf.py -s`.",
        "",
        "## Environnement",
        "",
        f"- Machine : {platform.machine()}, {platform.system()} {platform.release()}, Python {platform.python_version()}",
        "- PostgreSQL 17 (Docker local), API appelée en processus (TestClient, sans réseau), rôle applicatif + RLS",
        "- Une seule requête à la fois (pas de test de charge concurrente)",
        "",
        "## Jeu de données",
        "",
        f"Jeu fictif du générateur de démo, volume pilote : **{orders} commandes** sur 60 jours "
        f"({rows['ORDERS']} lignes de commande), {rows['DELIVERY']} événements de livraison, {rows['AD_SPEND']} "
        f"dépenses, {rows['SETTLEMENTS']} versements, {rows['SETTLEMENT_ALLOCATIONS']} allocations.",
        "",
        "## Imports (aperçu + validation, pipeline réel)",
        "",
        "| Fichier | Lignes | Durée |",
        "|---|---:|---:|",
        *[f"| {t.value} | {rows[t.value]} | {timings[t.value]:.1f} s |" for t in loader.ORDER],
        "",
        f"## Lectures ({RUNS} mesures après échauffement)",
        "",
        "| Requête | Médiane | p95 |",
        "|---|---:|---:|",
        *[f"| {label} | {m * 1000:.0f} ms | {p * 1000:.0f} ms |" for label, m, p in results],
        "",
        "Objectif CDC : tableau de bord p95 < 2 s sur 10 000 commandes ; import de 10 000 lignes < 60 s.",
        "",
        "Les calculs sont faits à la volée à chaque requête (aucun agrégat stocké). Au-delà de ce volume par période,"
        " prévoir des agrégats matérialisés avec invalidation à l'import.",
    ]
    out = Path(__file__).resolve().parents[3] / "docs" / "performance.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    assert orders > 9_000
    dash = next(p for label, _, p in results if label.startswith("Tableau de bord, 60"))
    assert dash < 2.0
    assert timings["ORDERS"] < 60
    assert res["imports"]["ORDERS"] > 0
