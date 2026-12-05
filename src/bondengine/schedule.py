"""Cash-flow schedule generation (backward from maturity, short first stub)."""
from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from functools import lru_cache

from .daycount import year_fraction
from .instruments import Bond


@dataclass(frozen=True)
class Period:
    ref_start: date        # notional (regular) period start; equals accrual_start unless stub
    ref_end: date
    accrual_start: date
    accrual_end: date      # unadjusted (street convention)
    pay_date: date         # business-day adjusted
    coupon: Decimal        # per 100 par


def add_months(anchor: date, months: int, eom: bool) -> date:
    total = anchor.year * 12 + (anchor.month - 1) + months
    y, m = divmod(total, 12)
    m += 1
    last = calendar.monthrange(y, m)[1]
    return date(y, m, last if eom else min(anchor.day, last))


def _nominal_dates(bond: Bond) -> list:
    step = 12 // bond.frequency
    eom = bond.eom_effective
    dates = [bond.maturity]
    k = 1
    while dates[-1] > bond.dated_date:
        dates.append(add_months(bond.maturity, -k * step, eom))
        k += 1
    dates.reverse()
    return dates


@lru_cache(maxsize=4096)
def build_schedule(bond: Bond) -> tuple:
    nominal = _nominal_dates(bond)
    periods = []
    for i in range(1, len(nominal)):
        rs, re_ = nominal[i - 1], nominal[i]
        a_start = max(rs, bond.dated_date)
        yf = year_fraction(
            bond.daycount, a_start, re_,
            ref_start=rs, ref_end=re_, frequency=bond.frequency, termination=bond.maturity, eom=bond.eom_effective,
        )
        coupon = Decimal(100) * bond.coupon_rate * yf
        periods.append(Period(rs, re_, a_start, re_, bond.calendar.adjust(re_, bond.bdc), coupon))
    return tuple(periods)
