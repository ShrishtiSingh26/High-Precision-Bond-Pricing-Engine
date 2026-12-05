"""Day-count conventions. All fractions are exact-ish Decimals (no floats)."""
from __future__ import annotations

import calendar
from datetime import date
from decimal import Decimal
from enum import Enum


class DayCount(str, Enum):
    ACT_360 = "ACT/360"
    ACT_365F = "ACT/365F"
    ACT_ACT_ISDA = "ACT/ACT ISDA"
    ACT_ACT_ICMA = "ACT/ACT ICMA"
    D30_360_US = "30/360 US"        # NASD/SIFMA 30U/360 incl. end-of-February rule
    D30_360_BOND = "30/360 BOND"    # ISDA 2006 Bond Basis (no end-of-February rule)
    D30E_360 = "30E/360"            # Eurobond basis
    D30E_360_ISDA = "30E/360 ISDA"


_THIRTY = {DayCount.D30_360_US, DayCount.D30_360_BOND, DayCount.D30E_360, DayCount.D30E_360_ISDA}


def _last_dom(d: date) -> bool:
    return d.day == calendar.monthrange(d.year, d.month)[1]


def days_between(dc: DayCount, d1: date, d2: date, termination: date | None = None, eom: bool = False) -> int:
    """Day count between d1 and d2 under the convention's day-counting rule.

    eom: the schedule is end-of-month; only then does 30/360 US apply its end-of-February rule.
    """
    if d2 < d1:
        raise ValueError(f"end date {d2} precedes start date {d1}")
    if dc not in _THIRTY:
        return (d2 - d1).days
    a, b = d1.day, d2.day
    if dc is DayCount.D30_360_US:
        feb1, feb2 = eom and d1.month == 2 and _last_dom(d1), eom and d2.month == 2 and _last_dom(d2)
        if feb1 and feb2:
            b = 30
        if feb1:
            a = 30
        if b == 31 and a >= 30:
            b = 30
        if a == 31:
            a = 30
    elif dc is DayCount.D30_360_BOND:
        if a == 31:
            a = 30
        if b == 31 and a == 30:
            b = 30
    elif dc is DayCount.D30E_360:
        a, b = min(a, 30), min(b, 30)
    else:  # 30E/360 ISDA
        if _last_dom(d1):
            a = 30
        if _last_dom(d2) and not (termination is not None and d2 == termination and d2.month == 2):
            b = 30
    return 360 * (d2.year - d1.year) + 30 * (d2.month - d1.month) + (b - a)


def year_fraction(
    dc: DayCount,
    d1: date,
    d2: date,
    *,
    ref_start: date | None = None,
    ref_end: date | None = None,
    frequency: int | None = None,
    termination: date | None = None,
    eom: bool = False,
) -> Decimal:
    """Year fraction d1->d2. ACT/ACT ICMA needs ref_start/ref_end/frequency."""
    if d2 < d1:
        raise ValueError(f"end date {d2} precedes start date {d1}")
    if d1 == d2:
        return Decimal(0)
    if dc is DayCount.ACT_360:
        return Decimal((d2 - d1).days) / 360
    if dc is DayCount.ACT_365F:
        return Decimal((d2 - d1).days) / 365
    if dc is DayCount.ACT_ACT_ISDA:
        if d1.year == d2.year:
            return Decimal((d2 - d1).days) / (366 if calendar.isleap(d1.year) else 365)
        y1_len = 366 if calendar.isleap(d1.year) else 365
        y2_len = 366 if calendar.isleap(d2.year) else 365
        first = (date(d1.year + 1, 1, 1) - d1).days
        last = (d2 - date(d2.year, 1, 1)).days
        return Decimal(first) / y1_len + Decimal(d2.year - d1.year - 1) + Decimal(last) / y2_len
    if dc is DayCount.ACT_ACT_ICMA:
        if ref_start is None or ref_end is None or not frequency:
            raise ValueError("ACT/ACT ICMA requires ref_start, ref_end and frequency")
        return Decimal((d2 - d1).days) / (Decimal(frequency) * (ref_end - ref_start).days)
    return Decimal(days_between(dc, d1, d2, termination, eom)) / 360
