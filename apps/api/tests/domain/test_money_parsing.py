"""Lecture des montants CSV : séparateurs de milliers stricts, aucune erreur ×100 silencieuse."""

import pytest

from app.domain.imports.values import ValueParseError, parse_money

OK = [
    (".", "300.00", "300.00"), (".", "1,234.50", "1234.50"), (".", "1,234,567", "1234567.00"),
    (".", "-45.00", "-45.00"), (".", "1 249.50 DH", "1249.50"),
    (",", "249,50", "249.50"), (",", "1.234,50", "1234.50"), (",", "1.234.567", "1234567.00"),
    (",", "1 249,50 DH", "1249.50"), (",", "300", "300.00"), (",", "1.234", "1234.00"),
]
BAD = [
    (",", "300.00", "Point décimal"), (",", "3.5", "Point décimal"), (",", "12.34.5", "illisible"),
    (",", "1.23,50", "illisible"), (",", "1,2,3", "illisible"),
    (".", "12,5", "Virgule décimale"), (".", "1,23.50", "illisible"), (".", "12,34,5", "illisible"),
]


@pytest.mark.parametrize(("sep", "raw", "expected"), OK)
def test_accepted(sep, raw, expected):
    assert str(parse_money(raw, sep)) == expected


@pytest.mark.parametrize(("sep", "raw", "message"), BAD)
def test_rejected_never_reinterpreted(sep, raw, message):
    with pytest.raises(ValueParseError) as e:
        parse_money(raw, sep)
    assert e.value.code == "INVALID_MONEY" and message in str(e.value)
