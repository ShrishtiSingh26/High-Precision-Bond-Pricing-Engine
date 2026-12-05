from datetime import date
from decimal import Decimal, localcontext

import pytest

from bondengine.calendars import BDC
from bondengine.daycount import DayCount
from bondengine.instruments import Bond
from bondengine.pricing import accrual, price_from_yield, yield_from_clean
from bondengine.solver import SolverError

D = Decimal


def closed_form(c, y, f, n):
    """Independent textbook annuity formula (settlement on a coupon date)."""
    with localcontext() as ctx:
        ctx.prec = 40
        i = y / f
        cp = 100 * c / f
        if i == 0:
            return cp * n + 100
        return cp * (1 - (1 + i) ** -n) / i + 100 * (1 + i) ** -n


@pytest.mark.parametrize("f", [1, 2, 4, 12])
@pytest.mark.parametrize("y", ["0.02", "0.05", "0.0875"])
def test_matches_closed_form_on_coupon_date(f, y):
    years = 7
    b = Bond("A", D("0.05"), date(2033, 1, 15), date(2026, 1, 15), f, DayCount.D30_360_US, BDC.UNADJUSTED)
    r = price_from_yield(b, date(2026, 1, 15), D(y))
    assert abs(r.clean - closed_form(D("0.05"), D(y), f, years * f)) < D("1e-25")
    assert r.accrued == 0


@pytest.mark.parametrize("f", [1, 2, 4, 12])
def test_par_bond_prices_at_100(f):
    b = Bond("A", D("0.0425"), date(2041, 3, 15), date(2026, 3, 15), f, DayCount.D30_360_US, BDC.UNADJUSTED)
    assert abs(price_from_yield(b, date(2026, 3, 15), D("0.0425")).clean - 100) < D("1e-25")


def test_eom_monthly_bond_february_coupons_follow_30_360_us():
    """Regression: Feb-28 -> Mar-31 must be a full 30-day month for an EOM schedule (found by property test)."""
    from bondengine.schedule import build_schedule
    b = Bond("E", D("0.06"), date(2030, 3, 31), date(2026, 3, 31), 12, DayCount.D30_360_US, BDC.UNADJUSTED, eom=True)
    cps = {p.accrual_end: p.coupon for p in build_schedule(b)}
    assert cps[date(2027, 3, 31)] == D("0.5")                      # Feb-28 -> Mar-31
    assert cps[date(2027, 2, 28)] == D("0.5") - D("0.5") / 30 * 2  # Jan-31 -> Feb-28 is 28 days (convention)


def test_clean_plus_accrued_is_dirty_and_accrued_value(bond10):
    r = price_from_yield(bond10, date(2026, 2, 15), D("0.06"))   # 30 days into a 5.00%/2 period
    assert r.clean + r.accrued == r.dirty
    assert abs(r.accrued - D(100) * D("0.05") * D(30) / 360) < D("1e-30")


def test_price_decreasing_in_yield(bond10):
    ps = [price_from_yield(bond10, date(2026, 5, 3), D(y) / 1000).clean for y in range(-10, 150, 5)]
    assert all(a > b for a, b in zip(ps, ps[1:]))


def test_yield_roundtrip_tight(bond10):
    for y in ["-0.004", "0.0001", "0.05", "0.1234", "0.5"]:
        p = price_from_yield(bond10, date(2026, 5, 3), D(y)).clean
        assert abs(yield_from_clean(bond10, date(2026, 5, 3), p) - D(y)) < D("1e-20")


def test_duration_and_convexity_match_finite_difference(bond10):
    s, y, h = date(2026, 5, 3), D("0.05"), D("1e-7")
    r = price_from_yield(bond10, s, y)
    up, dn = price_from_yield(bond10, s, y + h).dirty, price_from_yield(bond10, s, y - h).dirty
    assert abs((dn - up) / (2 * h) / r.dirty - r.modified) < D("1e-10")
    assert abs((up - 2 * r.dirty + dn) / h**2 / r.dirty - r.convexity) < D("1e-6")
    assert abs(r.dv01 - (dn - up) / (2 * h) / 10000) < D("1e-9")
    assert r.macaulay > r.modified > 0 and r.convexity > 0


def test_zero_coupon():
    b = Bond("Z", D(0), date(2031, 1, 15), date(2026, 1, 15), 2, DayCount.D30_360_US, BDC.UNADJUSTED)
    r = price_from_yield(b, date(2026, 1, 15), D("0.04"))
    assert abs(r.clean - 100 / D("1.02") ** 10) < D("1e-25")
    assert abs(r.macaulay - 5) < D("1e-25")           # zero-coupon Macaulay duration == maturity


def test_last_period_simple_interest():
    b = Bond("L", D("0.06"), date(2026, 7, 15), date(2020, 1, 15), 2, DayCount.D30_360_US, BDC.UNADJUSTED)
    r = price_from_yield(b, date(2026, 4, 15), D("0.05"))
    assert r.n_coupons == 1 and r.w == D("0.5")
    assert abs(r.dirty - 103 / (1 + D("0.5") * D("0.05") / 2)) < D("1e-25")
    assert abs(yield_from_clean(b, date(2026, 4, 15), r.clean) - D("0.05")) < D("1e-20")


def test_settlement_validation(bond10):
    with pytest.raises(ValueError):
        price_from_yield(bond10, date(2036, 1, 15), D("0.05"))
    with pytest.raises(ValueError):
        price_from_yield(bond10, date(2025, 1, 1), D("0.05"))
    with pytest.raises(ValueError):
        yield_from_clean(bond10, date(2026, 5, 3), D(0))


def test_unreachable_price_raises_not_hangs(bond10):
    with pytest.raises(SolverError):   # coupon date => accrued 0 => dirty 1e-30 needs y >> 4096
        yield_from_clean(bond10, date(2026, 7, 15), D("1e-30"))
    # huge prices are legitimate (yield -> -f): must solve, not raise
    y = yield_from_clean(bond10, date(2026, 5, 3), D("1e12"))
    assert -2 < y < 0
    assert abs(price_from_yield(bond10, date(2026, 5, 3), y).clean / D("1e12") - 1) < D("1e-20")


def test_settlement_on_coupon_date_rolls_to_next_period(bond10):
    a = accrual(bond10, date(2026, 7, 15))
    assert a.accrued == 0 and a.w == 1


def test_ignores_ambient_decimal_context(bond10):
    ref = price_from_yield(bond10, date(2026, 5, 3), D("0.05")).clean
    with localcontext() as ctx:
        ctx.prec = 5
        assert price_from_yield(bond10, date(2026, 5, 3), D("0.05")).clean == ref
