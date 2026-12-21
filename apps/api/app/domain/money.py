"""Conventions monétaires (CDC §6.1).

- Montants : Decimal, arrondis au centime en ROUND_HALF_UP.
- Ratios : Decimal arrondis à 4 décimales (0.7000 = 70,00 %), ROUND_HALF_UP.
- None = inconnu. Une valeur inconnue n'est JAMAIS convertie en zéro silencieusement.
- Aucune division par zéro : le résultat est None (affiché « — »), jamais Infinity / NaN.
"""

from collections.abc import Iterable
from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")
RATIO_PLACES = Decimal("0.0001")
ZERO = Decimal("0.00")


def money(value: Decimal | int | str) -> Decimal:
    """Convertit et arrondit au centime (ROUND_HALF_UP). Refuse les float."""
    if isinstance(value, float):
        raise TypeError("Les montants ne doivent jamais être des float.")
    d = value if isinstance(value, Decimal) else Decimal(value)
    if not d.is_finite():
        raise ValueError("Montant non fini.")
    return d.quantize(CENT, rounding=ROUND_HALF_UP)


def opt_money(value: Decimal | int | str | None) -> Decimal | None:
    return None if value is None else money(value)


def sum_known(values: Iterable[Decimal | None]) -> tuple[Decimal, int]:
    """Somme des valeurs connues et nombre de valeurs inconnues."""
    total, unknown = ZERO, 0
    for v in values:
        if v is None:
            unknown += 1
        else:
            total += v
    return money(total), unknown


def sum_strict(values: Iterable[Decimal | None]) -> Decimal | None:
    """Somme exacte, ou None dès qu'une composante est inconnue."""
    total, unknown = sum_known(values)
    return None if unknown else total


def add(*values: Decimal | None) -> Decimal | None:
    return sum_strict(values)


def sub(a: Decimal | None, b: Decimal | None) -> Decimal | None:
    return None if a is None or b is None else money(a - b)


def mul(quantity: int | None, unit: Decimal | None) -> Decimal | None:
    """quantité × prix unitaire. 0 × inconnu = 0 connu (aucune unité concernée)."""
    if quantity == 0:
        return ZERO
    if quantity is None or unit is None:
        return None
    return money(unit * quantity)


def ratio(numerator: Decimal | int | None, denominator: Decimal | int | None) -> Decimal | None:
    """numérateur / dénominateur à 4 décimales ; None si inconnu ou dénominateur nul."""
    if numerator is None or denominator is None or denominator == 0:
        return None
    return (Decimal(numerator) / Decimal(denominator)).quantize(RATIO_PLACES, rounding=ROUND_HALF_UP)
