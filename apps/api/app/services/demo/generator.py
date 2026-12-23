"""Jeu de données de démonstration ENTIÈREMENT FICTIF (aucune personne, boutique ou transporteur réel).

Déterministe : même graine + même date d'ancrage ⇒ mêmes fichiers. Les fichiers sont produits au format
des modèles CSV publics et chargés par le pipeline d'import réel (aperçu puis validation), pour que la
démo montre exactement le comportement du produit. Aucune donnée client (nom, téléphone, adresse).
"""

import random
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from decimal import Decimal

DEMO_LABEL = "DONNÉES FICTIVES — démonstration COD Profit Tracker"
DAYS = 60
SEED = 2026

PRODUCTS = [  # sku, nom, variante, coût, prix de vente
    ("DEMO-MONTRE-SPORT", "Montre sport (démo)", "noir", "95.00", "299.00"),
    ("DEMO-ECOUTEURS", "Écouteurs sans fil (démo)", "blanc", "70.00", "249.00"),
    ("DEMO-LAMPE-LED", "Lampe LED de bureau (démo)", None, "60.00", "199.00"),
    ("DEMO-SAC-DOS", "Sac à dos urbain (démo)", "gris", "110.00", "349.00"),
    ("DEMO-GOURDE", "Gourde isotherme (démo)", "750 ml", "35.00", "129.00"),
    ("DEMO-MASSEUR", "Masseur cervical (démo)", None, "150.00", "399.00"),
    ("DEMO-BROSSE", "Brosse lissante (démo)", None, "85.00", "189.00"),  # volontairement peu rentable
    ("DEMO-SUPPORT-TEL", "Support téléphone voiture (démo)", None, "25.00", "99.00"),
]
WEIGHTS = [16, 14, 10, 9, 12, 7, 11, 8]
CARRIERS = {  # nom fictif : (frais aller, supplément retour, taux de refus)
    "Transporteur Alpha (fictif)": ("30.00", "10.00", 0.20),
    "Transporteur Beta (fictif)": ("35.00", "15.00", 0.27),
}
CAMPAIGNS = [("Meta", "demo-hiver", None), ("Meta", "demo-montre", "DEMO-MONTRE-SPORT"),
             ("TikTok", "demo-gadgets", None)]
STATUS_LABEL = {"DELIVERED": "Livrée", "REFUSED": "Refusée", "CANCELLED": "Annulée", "SHIPPED": "Expédiée",
                "CONFIRMED": "Confirmée", "NEW": "Nouvelle", "RETURNED": "Retour après livraison"}


@dataclass
class DemoFiles:
    anchor: date
    start: date
    end: date
    files: dict[str, str] = field(default_factory=dict)  # type d'import → contenu CSV


def _csv(header: list[str], rows: list[list[object]]) -> str:
    out = [";".join(header)]
    for r in rows:
        out.append(";".join("" if v is None else str(v) for v in r))
    return "\n".join(out) + "\n"


def _m(v: Decimal) -> str:
    return str(v.quantize(Decimal("0.01")))


def generate(anchor: date, seed: int = SEED, *, days: int = DAYS, daily: tuple[int, int] = (3, 8)) -> DemoFiles:
    """Données couvrant les `days` jours qui précèdent `anchor` (exclu) ; `daily` = commandes par jour (min, max).

    Les paramètres par défaut donnent le jeu de démonstration ; des valeurs plus grandes servent aux mesures de
    performance (même distribution, plus de volume).
    """
    DAYS_ = days
    rng = random.Random(seed)
    start = anchor - timedelta(days=DAYS_)
    end = anchor - timedelta(days=1)
    by_sku = {p[0]: p for p in PRODUCTS}

    orders: list[list[object]] = []
    delivery: list[list[object]] = []
    delivered_for_cash: list[tuple[str, str, date, Decimal]] = []  # transporteur, commande, date, net attendu
    n = 1000
    for day in range(DAYS_):
        d = start + timedelta(days=day)
        age = (anchor - d).days
        for _ in range(rng.randint(*daily)):
            n += 1
            oid = f"DEMO-{n}"
            carrier = rng.choice(list(CARRIERS))
            out_fee, ret_fee, refusal = CARRIERS[carrier]
            created = datetime.combine(d, time(rng.randint(8, 22), rng.choice((0, 15, 30, 45))))
            skus = [rng.choices([p[0] for p in PRODUCTS], WEIGHTS)[0]]
            if rng.random() < 0.15:
                other = rng.choice([p[0] for p in PRODUCTS if p[0] != skus[0]])
                skus.append(other)
            r = rng.random()
            if age <= 2:
                status = "NEW" if r < 0.4 else "CONFIRMED" if r < 0.7 else "SHIPPED"
            elif age <= 5:
                status = "SHIPPED" if r < 0.6 else "DELIVERED" if r < 0.9 else "REFUSED"
            elif r < 0.07:
                status = "CANCELLED"
            elif r < 0.07 + refusal:
                status = "REFUSED"
            elif r < 0.10 + refusal:
                status = "RETURNED"
            elif age > 15 and r > 0.985:
                status = "SHIPPED"  # expédition sans nouvelles (file « À traiter »)
            else:
                status = "DELIVERED"
            channel, campaign, _ = rng.choice(CAMPAIGNS)
            status_at = created + timedelta(days=rng.randint(1, 3), hours=rng.randint(0, 6))
            due = Decimal(0)
            refund_amount: Decimal | None = None
            for i, sku in enumerate(skus, start=1):
                _, name, _v, _c, price = by_sku[sku]
                qty = 2 if i == 1 and rng.random() < 0.1 else 1
                due += Decimal(price) * qty
                if status == "RETURNED" and i == 1:
                    refund_amount = Decimal(price) * qty
                orders.append(["boutique-demo", oid, i, created.strftime("%Y-%m-%d %H:%M"), STATUS_LABEL[status],
                               status_at.strftime("%Y-%m-%d %H:%M") if status not in ("NEW", "CONFIRMED") else None,
                               sku, name, qty, price, "0.00", "0.00", "0.00",
                               "0.00" if status == "DELIVERED" else (_m(refund_amount) if refund_amount else None),
                               channel, campaign, f"DTRK{n}", carrier])
            if status in ("DELIVERED", "REFUSED", "RETURNED", "SHIPPED"):
                fee = Decimal(out_fee)
                ret = Decimal(ret_fee) if status in ("REFUSED", "RETURNED") else Decimal(0)
                collected = due if status in ("DELIVERED", "RETURNED") else None
                withheld = fee + ret if status != "SHIPPED" else None
                recovered = None
                if status in ("REFUSED", "RETURNED"):
                    recovered = "non" if rng.random() < 0.06 else "oui"
                delivery.append([oid, f"DTRK{n}", carrier, STATUS_LABEL[status],
                                 status_at.strftime("%Y-%m-%d %H:%M") if status != "SHIPPED"
                                 else (created + timedelta(days=1)).strftime("%Y-%m-%d %H:%M"),
                                 _m(fee), _m(ret) if status != "SHIPPED" else None,
                                 status_at.strftime("%Y-%m-%d %H:%M") if collected is not None else None,
                                 _m(collected) if collected is not None else None,
                                 _m(withheld) if withheld is not None else None, recovered])
                if collected is not None:
                    delivered_for_cash.append((carrier, oid, status_at.date(), collected - (withheld or 0)))

    # Versements hebdomadaires par transporteur ; la dernière semaine n'est pas encore versée.
    settlements: list[list[object]] = []
    allocations: list[list[object]] = []
    week0 = start
    k = 0
    while week0 + timedelta(days=7) <= end - timedelta(days=6):
        week1 = week0 + timedelta(days=7)
        for carrier in CARRIERS:
            items = [(o, a) for c, o, dd, a in delivered_for_cash if c == carrier and week0 <= dd < week1]
            if not items:
                continue
            k += 1
            ref = f"DEMO-VIR-{k:03d}"
            total = sum((a for _, a in items), Decimal(0))
            settlements.append([carrier, ref, (week1 + timedelta(days=3)).isoformat(), _m(total),
                                "Versement fictif"])
            for o, a in items:
                allocations.append([carrier, ref, o, _m(a), None, None])
        week0 = week1

    ad_rows: list[list[object]] = []
    for day in range(DAYS_):
        d = start + timedelta(days=day)
        for channel, campaign, sku in CAMPAIGNS:
            base = {"demo-hiver": 140, "demo-montre": 70, "demo-gadgets": 90}[campaign]
            amount = Decimal(base + rng.randint(-35, 45))
            ad_rows.append([d.isoformat(), channel, campaign, _m(amount), sku, None])

    files = DemoFiles(anchor=anchor, start=start, end=end)
    files.files["PRODUCTS"] = _csv(["sku", "unit_cost", "name", "variant"],
                                   [[p[0], p[3], p[1], p[2]] for p in PRODUCTS])
    files.files["ORDERS"] = _csv(
        ["source", "order_id", "order_line_id", "created_at", "status", "status_date", "sku", "product_name",
         "quantity", "unit_sale_price", "line_discount", "order_discount", "shipping_charge", "refund_amount",
         "channel", "campaign", "tracking_id", "carrier"], orders)
    files.files["DELIVERY"] = _csv(
        ["order_id", "tracking_id", "carrier", "status", "event_date", "outbound_fee", "return_fee", "delivered_at",
         "collected_amount", "withheld_fees", "goods_recovered"], delivery)
    files.files["AD_SPEND"] = _csv(["date", "channel", "campaign", "amount", "sku", "reference"], ad_rows)
    files.files["SETTLEMENTS"] = _csv(["carrier", "settlement_ref", "settlement_date", "received_amount", "note"],
                                      settlements)
    files.files["SETTLEMENT_ALLOCATIONS"] = _csv(
        ["carrier", "settlement_ref", "order_id", "allocated_amount", "allocation_ref", "note"], allocations)
    return files


DEMO_SETTINGS = {
    "default_packaging_fee": "4.00",
    "default_commission": "0.00",
    "default_other_variable_cost": "0.00",
    "stale_shipment_days": 10,
}
