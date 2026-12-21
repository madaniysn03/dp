"""Répartition exacte au centime par la méthode des plus grands restes (CDC §6.5).

- Poids : montants nets de ligne ; si tous nuls, quantités ; sinon rejet.
- Départage des restes égaux : identifiant de ligne croissant (déterministe).
- La somme allouée est toujours exactement égale au montant d'origine.
"""

from decimal import ROUND_FLOOR, Decimal

from app.domain.money import money
from app.domain.profitability.types import DomainValidationError


def allocate(total: Decimal | None, weights: list[tuple[str, Decimal]]) -> dict[str, Decimal | None]:
    if not weights:
        raise DomainValidationError("NO_LINES", "Aucune ligne pour répartir le montant.")
    if total is None:
        return {k: None for k, _ in weights}
    total = money(total)
    if any(w < 0 for _, w in weights):
        raise DomainValidationError("INVALID_WEIGHT", "Poids de répartition négatif.")
    weight_sum = sum((w for _, w in weights), Decimal(0))
    if weight_sum == 0:
        raise DomainValidationError("INVALID_WEIGHT", "Poids de répartition tous nuls.")

    sign = -1 if total < 0 else 1
    cents = int(abs(total) * 100)
    floors: dict[str, int] = {}
    remainders: list[tuple[Decimal, str]] = []
    for key, w in weights:
        exact = Decimal(cents) * w / weight_sum
        fl = int(exact.to_integral_value(rounding=ROUND_FLOOR))
        floors[key] = fl
        remainders.append((exact - fl, key))
    leftover = cents - sum(floors.values())
    # Plus grands restes d'abord ; à reste égal, identifiant croissant.
    for _, key in sorted(remainders, key=lambda r: (-r[0], r[1]))[:leftover]:
        floors[key] += 1
    return {k: money(Decimal(sign * floors[k]) / 100) for k, _ in weights}


def line_weights(lines: list[tuple[str, Decimal, int]]) -> list[tuple[str, Decimal]]:
    """(line_id, net, quantité) → poids : net si au moins un net > 0, sinon quantités."""
    if any(net > 0 for _, net, _ in lines):
        return [(lid, net) for lid, net, _ in lines]
    if all(q > 0 for _, _, q in lines):
        return [(lid, Decimal(q)) for lid, _, q in lines]
    raise DomainValidationError("INVALID_QUANTITY", "Aucune quantité valide pour la répartition.")
