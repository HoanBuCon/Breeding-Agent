"""Injectable time source. No other module may call ``datetime.now()``."""

from datetime import UTC, datetime, timedelta, timezone
from typing import Protocol

# Vietnam has no daylight saving, so a fixed offset is exact and avoids the tz database, which
# Windows does not ship.
VIETNAM_TIME = timezone(timedelta(hours=7))


def local_iso(moment: datetime) -> str:
    """ISO 8601 in Vietnam time, for anything people or the model read: a model shows the hour
    it is given and does not convert from UTC."""
    return moment.astimezone(VIETNAM_TIME).isoformat()


class Clock(Protocol):
    def now(self) -> datetime:
        """Current time, always timezone-aware UTC."""
        ...


class SystemClock:
    def now(self) -> datetime:
        return datetime.now(UTC)


class FrozenClock:
    """Clock for tests and evaluation runs; moves only when told to."""

    def __init__(self, at: datetime) -> None:
        if at.tzinfo is None:
            raise ValueError("FrozenClock needs a timezone-aware datetime")
        self._now = at.astimezone(UTC)

    def now(self) -> datetime:
        return self._now

    def advance(self, delta: timedelta) -> None:
        self._now += delta
