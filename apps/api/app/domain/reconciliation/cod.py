"""Trésorerie COD : attendu, reçu alloué, solde (CDC §5.7). Indépendant du résultat opérationnel.

Les frais retenus par le transporteur réduisent le versement attendu mais ne sont PAS une
seconde charge de résultat (ils sont déjà dans les coûts de la commande s'ils y figurent).
"""

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from app.domain.enums import OrderStatus as S
from app.domain.money import ZERO, money


class ExpectedBasis(StrEnum):
    OVERRIDE = "OVERRIDE"  # montant attendu saisi explicitement
    COLLECTED = "COLLECTED"  # montant collecté connu − retenues connues
    ESTIMATED = "ESTIMATED"  # montant dû sur commande livrée et/ou retenues inconnues (signalé)
    UNKNOWN = "UNKNOWN"


class ReconciliationState(StrEnum):
    NON_RAPPROCHE = "NON_RAPPROCHE"
    PARTIEL = "PARTIEL"
    RAPPROCHE = "RAPPROCHE"
    ECART = "ECART"
    INCONNU = "INCONNU"


@dataclass(frozen=True)
class CodInput:
    status: S
    potential_amount: Decimal
    collected_amount: Decimal | None = None
    withheld_fees: Decimal | None = None
    other_withholdings: Decimal | None = None
    expected_override: Decimal | None = None


@dataclass(frozen=True)
class Expected:
    amount: Decimal | None
    basis: ExpectedBasis


@dataclass(frozen=True)
class OrderReconciliation:
    expected: Expected
    received: Decimal
    balance: Decimal | None  # attendu − reçu alloué ; négatif = écart à investiguer
    state: ReconciliationState


def in_scope(c: CodInput, allocated: Decimal) -> bool:
    """Commandes suivies en trésorerie : livrées/retournées, ou avec données COD / allocations."""
    return (
        c.status in (S.DELIVERED, S.RETURNED)
        or allocated != 0
        or any(v is not None for v in (c.collected_amount, c.withheld_fees, c.other_withholdings, c.expected_override))
    )


def expected_amount(c: CodInput) -> Expected:
    if c.expected_override is not None:
        return Expected(money(c.expected_override), ExpectedBasis.OVERRIDE)
    if c.status == S.UNKNOWN and c.collected_amount is None:
        return Expected(None, ExpectedBasis.UNKNOWN)
    if c.collected_amount is not None:
        base, estimated = c.collected_amount, False
    elif c.status in (S.DELIVERED, S.RETURNED):
        # Estimation : montant dû de la commande livrée. Un remboursement versé séparément au
        # client n'est pas déduit sans preuve d'une retenue du transporteur.
        base, estimated = c.potential_amount, True
    else:
        base, estimated = ZERO, False  # rien collecté (refus, en cours…)
    withheld = c.withheld_fees
    if withheld is None:
        estimated = True
        withheld = ZERO
    amount = money(base - withheld - (c.other_withholdings or ZERO))
    return Expected(amount, ExpectedBasis.ESTIMATED if estimated else ExpectedBasis.COLLECTED)


def reconcile_order(c: CodInput, allocated: Decimal) -> OrderReconciliation:
    exp = expected_amount(c)
    received = money(allocated)
    if exp.amount is None:
        return OrderReconciliation(exp, received, None, ReconciliationState.INCONNU)
    balance = money(exp.amount - received)
    if balance < 0:
        state = ReconciliationState.ECART
    elif balance == 0:
        state = ReconciliationState.RAPPROCHE
    elif received == 0:
        state = ReconciliationState.NON_RAPPROCHE
    elif exp.amount > 0 and received > 0:
        state = ReconciliationState.PARTIEL
    else:
        state = ReconciliationState.ECART
    return OrderReconciliation(exp, received, balance, state)


class AllocationError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class SettlementPosition:
    received_amount: Decimal
    allocated: Decimal
    unallocated: Decimal


def settlement_position(received_amount: Decimal, allocations: list[Decimal]) -> SettlementPosition:
    allocated = money(sum(allocations, ZERO))
    return SettlementPosition(money(received_amount), allocated, money(received_amount - allocated))


def check_new_allocation(received_amount: Decimal, existing: list[Decimal], amount: Decimal,
                         *, is_correction: bool = False, note: str | None = None) -> None:
    """Interdit une allocation au-delà du montant disponible du versement.

    Un montant négatif n'est admis que comme correction explicite documentée (note).
    """
    if amount == 0:
        raise AllocationError("INVALID_ALLOCATION", "Le montant alloué ne peut pas être nul.")
    if amount < 0 and not (is_correction and note):
        raise AllocationError("INVALID_ALLOCATION", "Un montant négatif exige une correction documentée.")
    pos = settlement_position(received_amount, existing)
    if money(pos.allocated + amount) > pos.received_amount:
        raise AllocationError(
            "ALLOCATION_EXCEEDS_SETTLEMENT",
            f"Allocation supérieure au montant disponible du versement ({pos.unallocated} MAD).",
        )
    if money(pos.allocated + amount) < 0:
        raise AllocationError("INVALID_ALLOCATION", "La correction rendrait le total alloué négatif.")
