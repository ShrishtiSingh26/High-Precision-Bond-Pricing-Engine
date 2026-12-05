"""Business-day calendars and adjustment conventions."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from enum import Enum


class BDC(str, Enum):
    UNADJUSTED = "UNADJUSTED"
    FOLLOWING = "FOLLOWING"
    MODIFIED_FOLLOWING = "MODIFIED_FOLLOWING"
    PRECEDING = "PRECEDING"


@dataclass(frozen=True)
class Calendar:
    name: str = "WEEKENDS"
    holidays: frozenset = frozenset()

    def is_business_day(self, d: date) -> bool:
        return d.weekday() < 5 and d not in self.holidays

    def _roll(self, d: date, step: int) -> date:
        for _ in range(60):  # bounded: guards against a pathological all-holiday calendar
            if self.is_business_day(d):
                return d
            d += timedelta(days=step)
        raise ValueError("no business day found within 60 days")

    def adjust(self, d: date, bdc: BDC) -> date:
        if bdc is BDC.UNADJUSTED:
            return d
        if bdc is BDC.FOLLOWING:
            return self._roll(d, 1)
        if bdc is BDC.PRECEDING:
            return self._roll(d, -1)
        fwd = self._roll(d, 1)
        return fwd if fwd.month == d.month else self._roll(d, -1)


def _us_simple() -> frozenset:
    hol = set()
    for y in range(1990, 2100):
        hol.update({date(y, 1, 1), date(y, 7, 4), date(y, 12, 25)})
    return frozenset(hol)


_CALENDARS = {
    "WEEKENDS": Calendar("WEEKENDS"),
    "US_SIMPLE": Calendar("US_SIMPLE", _us_simple()),
}


def get_calendar(name: str) -> Calendar:
    try:
        return _CALENDARS[name]
    except KeyError:
        raise ValueError(f"unknown calendar {name!r}; known: {sorted(_CALENDARS)}") from None
