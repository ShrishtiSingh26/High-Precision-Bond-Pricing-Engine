from datetime import date
from decimal import Decimal

import pytest

from bondengine.calendars import BDC
from bondengine.curve import ZeroCurve, price_from_curve, z_spread_from_clean
from bondengine.daycount import DayCount
from bondengine.demand import fit_demand, optimal_ask, yield_elasticity_of_price
from bondengine.instruments import Bond

D = Decimal
V = date(2026, 1, 15)


def flat(r):
    return ZeroCurve(V, [(date(2027, 1, 15), D(r)), (date(2056, 1, 15), D(r))])


def bond():
    return Bond("C", D("0.05"), date(2036, 1, 15), V, 2, DayCount.D30_360_US, BDC.UNADJUSTED)


def test_flat_curve_df():
    c = flat("0.03")
    assert abs(c.df(date(2031, 1, 15)) - (-D("0.03") * c.t(date(2031, 1, 15))).exp()) < D("1e-28")
    assert c.df(V) == 1


def test_discount_factors_monotone_for_positive_rates():
    c = ZeroCurve(V, [(date(2027, 1, 15), D("0.02")), (date(2036, 1, 15), D("0.05"))])
    ds = [c.df(date(2026 + i // 2, 1 + 6 * (i % 2), 15)) for i in range(1, 40)]
    assert all(a > b for a, b in zip(ds, ds[1:]))


def test_zspread_roundtrip_and_monotone():
    c, b = flat("0.03"), bond()
    p0 = price_from_curve(b, c, V)[0]
    p1 = price_from_curve(b, c, V, D("0.01"))[0]
    assert p1 < p0
    assert abs(z_spread_from_clean(b, c, V, p1) - D("0.01")) < D("1e-14")


def test_curve_validation():
    with pytest.raises(ValueError):
        ZeroCurve(V, [])
    with pytest.raises(ValueError):
        ZeroCurve(V, [(V, D("0.01"))])
    with pytest.raises(ValueError):
        ZeroCurve(V, [(date(2027, 1, 1), D("0.01")), (date(2027, 1, 1), D("0.02"))])


def test_fit_recovers_known_elasticity():
    obs = [(p, 1000 * D(p) ** -3) for p in ("95", "97", "100", "102", "105")]
    f = fit_demand(obs)
    assert abs(f.epsilon + 3) < D("1e-25") and f.r2 > D("0.999999")
    assert abs(f.demand_at(D(100)) - D(1000) / 1000000) < D("1e-20")


def test_fit_validation():
    with pytest.raises(ValueError):
        fit_demand([("100", "5")])
    with pytest.raises(ValueError):
        fit_demand([("100", "5"), ("100", "6")])
    with pytest.raises(ValueError):
        fit_demand([("100", "5"), ("-1", "6")])


def test_optimal_ask_lerner_and_cap():
    assert optimal_ask(D(100), D(-3), D(100000)) == D(150)          # c*eps/(1+eps)
    assert optimal_ask(D(100), D(-3), D(50)) == D("100.5")           # risk cap binds
    assert optimal_ask(D(100), D("-0.5"), D(50)) == D("100.5")       # inelastic -> cap


def test_yield_elasticity_sign():
    assert yield_elasticity_of_price(D("7.5"), D("0.04")) == D("-0.30")
