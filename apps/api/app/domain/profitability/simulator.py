"""Seuil de rentabilité indicatif (CDC §6.7). Aucune recommandation automatique de dépense.

Hypothèses : volume, prix, coûts et taux de livraison constants sur la période analysée.
"""

from dataclasses import dataclass
from decimal import Decimal

from app.domain.money import ratio
from app.domain.profitability.types import Metric


@dataclass(frozen=True)
class BreakEven:
    computable: bool
    max_ad_budget: Decimal | None  # = contribution avant publicité
    min_revenue_to_ad_ratio: Decimal | None  # CA net / budget max
    message: str


def break_even(realized_revenue: Metric, contribution_before_ads: Metric) -> BreakEven:
    if not (realized_revenue.complete and contribution_before_ads.complete):
        return BreakEven(False, None, None,
                         "Non calculable : des revenus ou des coûts sont incomplets. Complétez les données manquantes.")
    contrib = contribution_before_ads.value
    assert contrib is not None and realized_revenue.value is not None
    if contrib <= 0:
        return BreakEven(True, None, None,
                         "Aucun budget publicitaire positif ne permet l'équilibre dans ce scénario.")
    min_ratio = ratio(realized_revenue.value, contrib) if realized_revenue.value > 0 else None
    return BreakEven(True, contrib, min_ratio,
                     "Budget publicitaire maximal théorique pour atteindre l'équilibre, à hypothèses constantes.")
