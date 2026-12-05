from datetime import date
from decimal import Decimal

import pytest

from bondengine.calendars import BDC, Calendar, get_calendar
from bondengine.daycount import DayCount
from bondengine.instruments import Bond
from bondengine.schedule import add_months, build_schedule


def mk(**kw):
    base = dict(bond_id="X", coupon_rate=Decimal("0.06"), maturity=date(2030, 6, 30), dated_date=date(2025, 3, 1),
                frequency=2, daycount=DayCount.D30_360_US, bdc=BDC.UNADJUSTED)
    base.update(kw)
    return Bond(**base)


def test_short_first_stub_and_coupon():
    s = build_schedule(mk())
    assert s[0].accrual_start == date(2025, 3, 1) and s[0].ref_start == date(2024, 12, 31)
    assert s[0].accrual_end == date(2025, 6, 30)
    assert s[0].coupon < Decimal(3)            # stub pays less than a full 3.00
    assert all(p.coupon == Decimal(3) for p in s[1:])


def test_eom_roll_and_clamping():
    assert add_months(date(2025, 8, 31), -6, eom=False) == date(2025, 2, 28)
    assert add_months(date(2025, 2, 28), 6, eom=True) == date(2025, 8, 31)
    s = build_schedule(mk(maturity=date(2030, 2, 28), eom=True))
    assert all(p.ref_end.day in (31, 30, 28, 29) for p in s)
    assert s[-1].ref_start == date(2029, 8, 31)


def test_schedule_contiguous_and_ends_at_maturity():
    s = build_schedule(mk(frequency=4))
    for a, b in zip(s, s[1:]):
        assert a.accrual_end == b.accrual_start and a.accrual_end < b.accrual_end
    assert s[-1].accrual_end == date(2030, 6, 30)


@pytest.mark.parametrize("bdc", [BDC.FOLLOWING, BDC.MODIFIED_FOLLOWING, BDC.PRECEDING])
def test_pay_dates_are_business_days(bdc):
    cal = get_calendar("US_SIMPLE")
    for p in build_schedule(mk(bdc=bdc, calendar=cal, maturity=date(2031, 12, 25))):
        assert cal.is_business_day(p.pay_date)


def test_modified_following_never_crosses_month():
    cal = Calendar()
    assert cal.adjust(date(2024, 8, 31), BDC.MODIFIED_FOLLOWING) == date(2024, 8, 30)   # Sat -> Fri
    assert cal.adjust(date(2024, 8, 31), BDC.FOLLOWING) == date(2024, 9, 2)


def test_validation():
    with pytest.raises(ValueError):
        mk(frequency=3)
    with pytest.raises(ValueError):
        mk(maturity=date(2020, 1, 1))
    with pytest.raises(ValueError):
        mk(coupon_rate=Decimal("1.5"))
