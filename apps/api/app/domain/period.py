"""Périodes et regroupement par jour dans le fuseau de la boutique (Africa/Casablanca par défaut).

UI : date de début et date de fin INCLUSIVES.
Backend : intervalle [début 00:00 local, lendemain de la fin 00:00 local[ converti en UTC.
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

DEFAULT_TZ = "Africa/Casablanca"


@dataclass(frozen=True)
class Period:
    start: date  # inclusive
    end: date  # inclusive

    def __post_init__(self) -> None:
        if self.end < self.start:
            raise ValueError("La date de fin précède la date de début.")

    @property
    def days(self) -> int:
        return (self.end - self.start).days + 1

    def previous(self) -> "Period":
        """Période précédente de même longueur (comparaison)."""
        return Period(self.start - timedelta(days=self.days), self.start - timedelta(days=1))

    def utc_bounds(self, tz: str = DEFAULT_TZ) -> tuple[datetime, datetime]:
        """[début inclus, fin exclue[ en UTC, conformes aux changements d'heure du fuseau."""
        zone = ZoneInfo(tz)
        start = datetime.combine(self.start, time.min, tzinfo=zone)
        end = datetime.combine(self.end + timedelta(days=1), time.min, tzinfo=zone)
        return start.astimezone(UTC), end.astimezone(UTC)

    def contains_day(self, d: date) -> bool:
        return self.start <= d <= self.end


def local_day(ts: datetime, tz: str = DEFAULT_TZ) -> date:
    if ts.tzinfo is None:
        raise ValueError("Horodatage sans fuseau : refusé.")
    return ts.astimezone(ZoneInfo(tz)).date()


def iter_days(period: Period) -> list[date]:
    return [period.start + timedelta(days=i) for i in range(period.days)]
