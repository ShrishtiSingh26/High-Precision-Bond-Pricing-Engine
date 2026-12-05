"""Zero curve (continuous compounding, ACT/365F), log-linear discount factors."""
from __future__ import annotations

from bisect import bisect_right
from datetime import date
from decimal import Decimal

from .daycount import DayCount, year_fraction
from .instruments import Bond
from .pricing import accrual, deterministic
from .solver import SolverError, rtsafe


class ZeroCurve:
    def __init__(self, valuation_date: date, points: list):
        if not points:
            raise ValueError("curve needs at least one pillar")
        pts = sorted(points)
        self.valuation_date = valuation_date
        self.times, self.rt = [], []   # rt = r*t, interpolated linearly => log-linear DF
        last = None
        for d, r in pts:
            if d <= valuation_date:
                raise ValueError("pillar must be after valuation date")
            if last is not None and d == last:
                raise ValueError("duplicate pillar date")
            last = d
            t = self.t(d)
            self.times.append(t)
            self.rt.append(Decimal(r) * t)

    def t(self, d: date) -> Decimal:
        return year_fraction(DayCount.ACT_365F, self.valuation_date, d)

    @deterministic
    def df(self, d: date) -> Decimal:
        t = self.t(d)
        if t <= 0:
            return Decimal(1)
        ts = self.times
        if t <= ts[0]:
            rt = self.rt[0] / ts[0] * t                       # flat zero rate before first pillar
        elif t >= ts[-1]:
            rt = self.rt[-1] / ts[-1] * t                     # flat zero rate after last pillar
        else:
            i = bisect_right(ts, t)
            w = (t - ts[i - 1]) / (ts[i] - ts[i - 1])
            rt = self.rt[i - 1] + (self.rt[i] - self.rt[i - 1]) * w
        return (-rt).exp()


@deterministic
def _curve_flows(bond: Bond, curve: ZeroCurve, settle: date):
    if settle < curve.valuation_date:
        raise ValueError("settlement precedes curve valuation date")
    acc = accrual(bond, settle)
    ts = curve.t(settle)
    dfs = curve.df(settle)
    flows = []
    last = len(acc.remaining) - 1
    for i, p in enumerate(acc.remaining):
        cf = p.coupon + (bond.redemption if i == last else 0)
        pay = max(p.pay_date, settle)
        flows.append((cf, curve.df(pay) / dfs, curve.t(pay) - ts))
    return acc, flows


@deterministic
def price_from_curve(bond: Bond, curve: ZeroCurve, settle: date, z_spread: Decimal = Decimal(0)):
    """Returns (clean, dirty, accrued)."""
    acc, flows = _curve_flows(bond, curve, settle)
    dirty = sum((cf * d * (-z_spread * tau).exp() for cf, d, tau in flows), Decimal(0))
    return dirty - acc.accrued, dirty, acc.accrued


@deterministic
def z_spread_from_clean(bond: Bond, curve: ZeroCurve, settle: date, clean: Decimal) -> Decimal:
    if clean <= 0:
        raise ValueError("clean price must be positive")
    acc, flows = _curve_flows(bond, curve, settle)
    target = clean + acc.accrued

    def fn(z: Decimal):
        P = dP = Decimal(0)
        for cf, d, tau in flows:
            pv = cf * d * (-z * tau).exp()
            P += pv
            dP -= tau * pv
        return P - target, dP

    lo, hi = Decimal("-0.9"), Decimal("20")
    if fn(lo)[0] < 0 or fn(hi)[0] > 0:
        raise SolverError("z-spread outside [-90%, 2000%]")
    return rtsafe(fn, lo, hi, Decimal("0.01"), tol=Decimal("1e-16"), decreasing=True)
