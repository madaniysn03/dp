from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from app.core.errors import ApiError
from app.domain.period import Period
from app.models import Store

MAX_DAYS = 366


def resolve_period(store: Store, start: date | None, end: date | None) -> Period:
    """Par défaut : les 30 derniers jours (aujourd'hui inclus), dans le fuseau de la boutique."""
    today = datetime.now(ZoneInfo(store.timezone)).date()
    if start is None and end is None:
        return Period(today - timedelta(days=29), today)
    if start is None or end is None:
        raise ApiError(422, "INVALID_PERIOD", "Indiquez une date de début et une date de fin.")
    if end < start:
        raise ApiError(422, "INVALID_PERIOD", "La date de fin précède la date de début.")
    if (end - start).days + 1 > MAX_DAYS:
        raise ApiError(422, "INVALID_PERIOD", "Période limitée à 366 jours.")
    return Period(start, end)
