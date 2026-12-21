"""Sérialisation JSON des résultats du moteur : montants en chaînes décimales, jamais de float."""

import dataclasses
import uuid
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Any

from app.domain.profitability.types import Metric


def out(v: Any) -> Any:
    if v is None or isinstance(v, bool | int | str):
        return v
    if isinstance(v, Decimal):
        return str(v)
    if isinstance(v, Enum):
        return v.value
    if isinstance(v, datetime | date):
        return v.isoformat()
    if isinstance(v, uuid.UUID):
        return str(v)
    if isinstance(v, Metric):
        return {"value": out(v.value), "complete": v.complete, "known_subtotal": out(v.known_subtotal),
                "reason": v.reason}
    if dataclasses.is_dataclass(v):
        return {f.name: out(getattr(v, f.name)) for f in dataclasses.fields(v)}
    if isinstance(v, dict):
        return {str(out(k)): out(x) for k, x in v.items()}
    if isinstance(v, list | tuple | set | frozenset):
        return [out(x) for x in v]
    if isinstance(v, float):
        raise TypeError("float interdit pour les montants")
    raise TypeError(f"Type non sérialisable : {type(v)!r}")
