"""Trésorerie COD (CDC §5.7) et périodes / fuseau (CDC §6.1)."""

from datetime import UTC, date, datetime
from decimal import Decimal as D

import pytest
from factories import order

from zoneinfo import ZoneInfo

from app.domain.enums import OrderStatus as S
from app.domain.period import Period, local_day
from app.domain.profitability.order import compute_order
CASA = ZoneInfo("Africa/Casablanca")

from app.domain.reconciliation.cod import (  # noqa: E402
    AllocationError,
    CodInput,
    ExpectedBasis,
    ReconciliationState,
    check_new_allocation,
    in_scope,
    reconcile_order,
    settlement_position,
)


def test_cod_balance_partial_and_contribution_unchanged():
    o = order(status=S.DELIVERED)
    before = compute_order(o).contribution_before_ads
    c = CodInput(S.DELIVERED, D("249"), collected_amount=D("249"), withheld_fees=D("35"))
    rec = reconcile_order(c, D("150"))
    assert rec.expected.amount == D("214.00") and rec.expected.basis == ExpectedBasis.COLLECTED
    assert rec.balance == D("64.00") and rec.state == ReconciliationState.PARTIEL
    # Recevoir un versement ne modifie pas la contribution (trésorerie séparée).
    assert compute_order(o).contribution_before_ads == before


def test_cod_states():
    c = CodInput(S.DELIVERED, D("249"), collected_amount=D("249"), withheld_fees=D("35"))
    assert reconcile_order(c, D("0")).state == ReconciliationState.NON_RAPPROCHE
    assert reconcile_order(c, D("214")).state == ReconciliationState.RAPPROCHE
    over = reconcile_order(c, D("250"))
    assert over.state == ReconciliationState.ECART and over.balance == D("-36.00")


def test_cod_estimated_when_collection_unknown():
    rec = reconcile_order(CodInput(S.DELIVERED, D("249")), D("0"))
    assert rec.expected.amount == D("249.00") and rec.expected.basis == ExpectedBasis.ESTIMATED


def test_cod_refused_with_withheld_fee_is_negative_expected():
    rec = reconcile_order(CodInput(S.REFUSED, D("249"), withheld_fees=D("10")), D("0"))
    assert rec.expected.amount == D("-10.00")


def test_cod_unknown_status():
    assert reconcile_order(CodInput(S.UNKNOWN, D("249")), D("0")).state == ReconciliationState.INCONNU


def test_cod_scope():
    assert not in_scope(CodInput(S.SHIPPED, D("249")), D("0"))
    assert in_scope(CodInput(S.RETURNED, D("249")), D("0"))


def test_allocation_limits():
    check_new_allocation(D("300"), [D("150")], D("150"))
    with pytest.raises(AllocationError) as e:
        check_new_allocation(D("300"), [D("150")], D("150.01"))
    assert e.value.code == "ALLOCATION_EXCEEDS_SETTLEMENT"
    with pytest.raises(AllocationError):
        check_new_allocation(D("300"), [D("150")], D("-10"))
    check_new_allocation(D("300"), [D("150")], D("-10"), is_correction=True, note="double saisie")
    pos = settlement_position(D("300"), [D("150"), D("100")])
    assert pos.unallocated == D("50.00")


def test_period_inclusive_bounds_casablanca():
    p = Period(date(2026, 12, 1), date(2026, 12, 7))
    start, end = p.utc_bounds()
    # Bornes = minuit LOCAL (le décalage UTC vient de la base tz : jamais codé en dur).
    assert start.tzinfo == UTC and end.tzinfo == UTC
    assert start.astimezone(CASA) == datetime(2026, 12, 1, 0, 0, tzinfo=CASA)
    assert end.astimezone(CASA) == datetime(2026, 12, 8, 0, 0, tzinfo=CASA)
    assert p.days == 7 and p.previous() == Period(date(2026, 11, 24), date(2026, 11, 30))


def test_local_day_grouping_and_naive_refused():
    last_minute = datetime(2026, 12, 1, 23, 59, tzinfo=CASA).astimezone(UTC)
    next_day = datetime(2026, 12, 2, 0, 0, tzinfo=CASA).astimezone(UTC)
    assert local_day(last_minute) == date(2026, 12, 1)
    assert local_day(next_day) == date(2026, 12, 2)
    with pytest.raises(ValueError):
        local_day(datetime(2026, 12, 1, 12, 0))


def test_offset_change_inside_period():
    # Le Maroc change de décalage UTC dans l'année (Ramadan) : une période qui traverse le
    # changement garde des bornes à minuit local et une durée réelle ≠ 24 h × jours.
    p = Period(date(2026, 1, 1), date(2026, 12, 31))
    start, end = p.utc_bounds()
    assert start.astimezone(CASA).hour == 0 and end.astimezone(CASA).hour == 0
    offsets = {datetime(2026, m, 1, 12, tzinfo=CASA).utcoffset() for m in range(1, 13)}
    assert len(offsets) >= 2


def test_invalid_period():
    with pytest.raises(ValueError):
        Period(date(2026, 12, 2), date(2026, 12, 1))
