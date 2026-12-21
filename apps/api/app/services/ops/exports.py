"""Exports CSV (séparateur « ; », BOM UTF-8, cellules protégées contre l'injection de formules).

Montants en chaînes décimales à point ; une cellule vide signifie « inconnu », jamais 0.
"""

import re
from collections.abc import Iterable, Sequence
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.csv_export import to_csv as _to_csv
from app.domain.period import Period
from app.services.analytics.dashboard import compute_all
from app.services.analytics.loader import load_orders
from app.services.analytics.products import list_products
from app.services.api_access import StoreAccessLike
from app.services.ops.ads import list_spend
from app.services.ops.cash import _reconciliations, _settlement_rows


_AMOUNT = re.compile(r"-?\d+\.\d{2,4}")


def _num(v: object) -> object:
    """Les montants déjà sérialisés (chaînes) redeviennent décimaux : un négatif n'est pas une formule."""
    return Decimal(v) if isinstance(v, str) and _AMOUNT.fullmatch(v) else v


def to_csv(header: Sequence[str], rows: Iterable[Sequence[object]], *, preamble: Sequence[Sequence[str]]) -> str:
    return _to_csv(header, ([_num(c) for c in r] for r in rows), preamble=preamble)


def _preamble(access: StoreAccessLike, period: Period, title: str) -> list[list[str]]:
    return [[f"{title} — {access.store.name}"],
            [f"Période (inclusive) : {period.start.isoformat()} → {period.end.isoformat()} ({access.store.timezone})"],
            [f"Exporté le {date.today().isoformat()} — montants en MAD ; cellule vide = inconnu"]]


def orders_csv(db: Session, access: StoreAccessLike, period: Period) -> str:
    loaded, results, _ = compute_all(load_orders(db, access.store, period=period))
    rows = []
    for lo, r in sorted(zip(loaded, results, strict=True), key=lambda x: x[0].row.created_at_source):
        o = lo.row
        c = r.costs
        rows.append([o.source, o.external_order_id, o.created_at_source.isoformat(), o.status, o.raw_status,
                     lo.carrier, o.tracking_id, o.channel, o.campaign_key, r.potential_amount, lo.input.refund_amount,
                     r.realized_net_revenue, c.product_cost, c.outbound_fee, c.return_fee, c.packaging_fee,
                     c.commission, c.other_variable_cost, r.direct_cost, r.contribution_before_ads,
                     "oui" if r.complete else "non", ", ".join(r.missing)])
    return to_csv(["source", "commande", "creee_le", "statut", "statut_source", "transporteur", "suivi", "canal",
                   "campagne", "montant_du", "remboursement", "ca_realise", "cout_produit", "frais_aller",
                   "frais_retour", "emballage", "commission", "autres_frais", "couts_directs",
                   "contribution_avant_pub", "complete", "donnees_manquantes"], rows,
                  preamble=_preamble(access, period, "Commandes"))


def products_csv(db: Session, access: StoreAccessLike, period: Period) -> str:
    data = list_products(db, access, period)
    rows = []
    for p in data["items"]:
        s = p["summary"] or {}
        m = lambda k: (s.get(k) or {}).get("value")  # noqa: E731
        rows.append([p["sku"], p["name"], p["variant"], p["current_unit_cost"], s.get("orders", 0),
                     s.get("units_ordered", 0), s.get("units_delivered", 0), m("delivery_rate_closed"),
                     m("realized_revenue"), m("direct_costs"), m("contribution_before_ads"),
                     s.get("assigned_ad_spend"), m("contribution_after_assigned_ads"), p["lines_missing_cost"]])
    rows.append(["Publicité non allouée", None, None, None, None, None, None, None, None, None, None,
                 data["unallocated_ad_spend"], None, None])
    return to_csv(["sku", "nom", "variante", "cout_actuel", "commandes", "unites_commandees", "unites_livrees",
                   "taux_livraison", "ca_realise", "couts_directs", "contribution_avant_pub", "pub_affectee",
                   "contribution_apres_pub_affectee", "lignes_sans_cout"], rows,
                  preamble=_preamble(access, period, "Produits"))


def cash_csv(db: Session, access: StoreAccessLike, period: Period) -> str:
    rows = [[r["source"], r["external_order_id"], r["created_at"], r["status"], r["carrier"], r["expected"],
             r["expected_basis"], r["collected_amount"], r["withheld_fees"], r["received"], r["balance"], r["state"]]
            for r in _reconciliations(db, access, period)]
    return to_csv(["source", "commande", "creee_le", "statut", "transporteur", "attendu", "base_attendu", "collecte",
                   "frais_retenus", "recu_alloue", "solde", "etat"], rows,
                  preamble=_preamble(access, period, "Trésorerie COD (hors résultat)"))


def settlements_csv(db: Session, access: StoreAccessLike, period: Period) -> str:
    rows = [[s["carrier"], s["external_reference"], s["received_at"], s["received_amount"], s["allocated"],
             s["unallocated"], s["note"]] for s in _settlement_rows(db, access, period)]
    return to_csv(["transporteur", "reference", "recu_le", "montant_recu", "alloue", "non_alloue", "note"], rows,
                  preamble=_preamble(access, period, "Versements"))


def ads_csv(db: Session, access: StoreAccessLike, period: Period) -> str:
    data = list_spend(db, access, period, None)
    rows = [[a["spend_date"], a["channel"], a["campaign_key"], a["sku"], a["source_reference"], a["amount"],
             "import" if a["origin"] == "IMPORT" else "saisie"] for a in data["items"]]
    return to_csv(["date", "canal", "campagne", "sku", "reference", "montant", "origine"], rows,
                  preamble=_preamble(access, period, f"Publicité — couverture : {data['coverage']['state']}"))


EXPORTS = {"orders": orders_csv, "products": products_csv, "cash": cash_csv, "settlements": settlements_csv,
           "ad-spend": ads_csv}
