from datetime import date
from decimal import Decimal

import pytest

from bondengine.daycount import DayCount as D, days_between, year_fraction as yf


def test_act_act_isda_known_value():
    # ISDA definitions example: 2003-11-01 -> 2004-05-01 = 61/365 + 121/366
    exp = Decimal(61) / 365 + Decimal(121) / 366
    assert yf(D.ACT_ACT_ISDA, date(2003, 11, 1), date(2004, 5, 1)) == exp


def test_30_360_variants_end_of_month():
    a, b = date(2007, 1, 31), date(2007, 3, 31)
    assert days_between(D.D30_360_US, a, b) == 60
    assert days_between(D.D30_360_BOND, a, b) == 60
    assert days_between(D.D30E_360, a, b) == 60
    assert days_between(D.D30_360_US, date(2007, 1, 30), date(2007, 3, 31)) == 60
    assert days_between(D.D30_360_US, date(2007, 1, 15), date(2007, 3, 31)) == 76   # D2 stays 31
    assert days_between(D.D30E_360, date(2007, 1, 15), date(2007, 3, 31)) == 75


def test_30e_360_isda_february_termination():
    t = date(2008, 2, 29)
    assert days_between(D.D30E_360_ISDA, date(2007, 8, 31), t, termination=t) == 179
    assert days_between(D.D30E_360_ISDA, date(2007, 8, 31), t) == 180


def test_act_basis():
    assert yf(D.ACT_360, date(2024, 1, 1), date(2024, 7, 1)) == Decimal(182) / 360
    assert yf(D.ACT_365F, date(2024, 1, 1), date(2025, 1, 1)) == Decimal(366) / 365


def test_icma_regular_period_is_exactly_one_over_f():
    r = yf(D.ACT_ACT_ICMA, date(2024, 1, 15), date(2024, 7, 15),
           ref_start=date(2024, 1, 15), ref_end=date(2024, 7, 15), frequency=2)
    assert r == Decimal(1) / 2


def test_icma_requires_reference_period():
    with pytest.raises(ValueError):
        yf(D.ACT_ACT_ICMA, date(2024, 1, 1), date(2024, 2, 1))


def test_reversed_dates_rejected():
    with pytest.raises(ValueError):
        yf(D.ACT_360, date(2024, 2, 1), date(2024, 1, 1))


@pytest.mark.parametrize("dc", [D.ACT_ACT_ISDA, D.ACT_360, D.ACT_365F])
def test_additivity(dc):
    a, b, c = date(2023, 3, 10), date(2024, 2, 29), date(2025, 7, 1)
    assert yf(dc, a, b) + yf(dc, b, c) == pytest.approx(yf(dc, a, c), abs=Decimal("1e-25"))


def test_30_360_end_of_february_rule():
    # Feb-28 (month end) -> Mar-31: NASD rule gives 30 days; ISDA Bond Basis gives 33.
    a, b = date(2025, 2, 28), date(2025, 3, 31)
    assert days_between(D.D30_360_US, a, b, eom=True) == 30
    assert days_between(D.D30_360_US, a, b, eom=False) == 33       # rule off for non-EOM schedules
    assert days_between(D.D30_360_BOND, a, b) == 33
    assert days_between(D.D30_360_US, date(2024, 2, 29), date(2025, 2, 28), eom=True) == 360
