"""Bond term sheet (immutable, hashable, validated)."""
from __future__ import annotations

import calendar as _cal
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from .calendars import BDC, Calendar
from .daycount import DayCount

VALID_FREQUENCIES = (1, 2, 4, 12)


@dataclass(frozen=True)
class Bond:
    bond_id: str
    coupon_rate: Decimal            # annual, as a fraction (0.05 = 5%); 0 => zero coupon
    maturity: date
    dated_date: date                # accrual start of first period
    frequency: int = 2
    daycount: DayCount = DayCount.D30_360_US
    bdc: BDC = BDC.MODIFIED_FOLLOWING
    calendar: Calendar = field(default_factory=Calendar)
    eom: bool = True
    redemption: Decimal = Decimal(100)   # per 100 par

    def __post_init__(self) -> None:
        if self.frequency not in VALID_FREQUENCIES:
            raise ValueError(f"frequency must be one of {VALID_FREQUENCIES}")
        if not (Decimal(0) <= self.coupon_rate <= Decimal(1)):
            raise ValueError("coupon_rate must be in [0, 1]")
        if self.maturity <= self.dated_date:
            raise ValueError("maturity must be after dated_date")
        if self.redemption <= 0:
            raise ValueError("redemption must be positive")

    @property
    def eom_effective(self) -> bool:
        """End-of-month rolling applies only if requested AND maturity is a month-end."""
        return self.eom and self.maturity.day == _cal.monthrange(self.maturity.year, self.maturity.month)[1]
