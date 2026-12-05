"""Yield-based (street convention) pricing, accrued interest, risk measures.

Dirty price at yield y (compounding = coupon frequency f), n remaining coupons,
w = fraction of the current period remaining to the next coupon:

    P = sum_{k=0}^{n-1} c_k / (1+y/f)^(w+k)  +  R / (1+y/f)^(w+n-1)

For n == 1 the SIFMA simple-interest convention is used: P = (c+R)/(1 + w*y/f).
Only ONE fractional power is evaluated per price; the rest is repeated
multiplication by v = 1/(1+y/f). Derivatives come from the same loop.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_EVEN, Context, Decimal, localcontext
from functools import wraps

from .daycount import days_between, year_fraction
from .instruments import Bond
from .schedule import Period, build_schedule
from .solver import SolverError, rtsafe

CTX = Context(prec=34, rounding=ROUND_HALF_EVEN)   # fixed context => bit-for-bit determinism
ZERO, ONE = Decimal(0), Decimal(1)


def deterministic(fn):
    @wraps(fn)
    def inner(*a, **k):
        with localcontext(CTX):
            return fn(*a, **k)
    return inner


@dataclass(frozen=True)
class Accrual:
    remaining: tuple          # Periods with accrual_end > settlement
    accrued: Decimal          # per 100 par
    w: Decimal                # fraction of current period left (0 < w <= 1)


@dataclass(frozen=True)
class PriceResult:
    clean: Decimal
    dirty: Decimal
    accrued: Decimal
    yield_: Decimal
    macaulay: Decimal         # years
    modified: Decimal         # years
    convexity: Decimal        # d2P/dy2 / P
    dv01: Decimal             # price change per 1bp, per 100 par
    w: Decimal
    n_coupons: int


@deterministic
def accrual(bond: Bond, settle: date) -> Accrual:
    if settle < bond.dated_date:
        raise ValueError("settlement precedes dated date")
    if settle >= bond.maturity:
        raise ValueError("settlement on/after maturity")
    sched = build_schedule(bond)
    idx = next(i for i, p in enumerate(sched) if p.accrual_end > settle)
    p: Period = sched[idx]
    accrued = Decimal(100) * bond.coupon_rate * year_fraction(
        bond.daycount, p.accrual_start, settle if settle > p.accrual_start else p.accrual_start,
        ref_start=p.ref_start, ref_end=p.ref_end, frequency=bond.frequency, termination=bond.maturity,
        eom=bond.eom_effective)
    e = days_between(bond.daycount, p.ref_start, p.ref_end, bond.maturity, bond.eom_effective)
    dsc = days_between(bond.daycount, settle, p.ref_end, bond.maturity, bond.eom_effective)
    w = Decimal(dsc) / Decimal(e)
    return Accrual(sched[idx:], accrued, w)


def _flows(bond: Bond, acc: Accrual) -> list:
    f = [p.coupon for p in acc.remaining]
    f[-1] += bond.redemption
    return f


def _pv(flows: list, w: Decimal, y: Decimal, freq: int):
    """Return (P, P', P'', sum(t*pv)) for yield y."""
    f = Decimal(freq)
    if len(flows) == 1:
        k = ONE + w * y / f
        if k <= 0:
            raise SolverError("yield below -f/w")
        c = flows[0]
        a = w / f
        return c / k, -c * a / k**2, 2 * c * a**2 / k**3, None
    base = ONE + y / f
    if base <= 0:
        raise SolverError("yield <= -f")
    v = ONE / base
    vk = v ** w if w != 0 else ONE
    t, P, D1, D2 = w, ZERO, ZERO, ZERO
    for c in flows:
        pv = c * vk
        P += pv
        tp = t * pv
        D1 += tp
        D2 += tp * (t + 1)
        vk *= v
        t += 1
    return P, -(v / f) * D1, (v * v / (f * f)) * D2, D1


@deterministic
def price_from_yield(bond: Bond, settle: date, y: Decimal) -> PriceResult:
    acc = accrual(bond, settle)
    flows = _flows(bond, acc)
    freq = bond.frequency
    P, dP, d2P, D1 = _pv(flows, acc.w, y, freq)
    mod = -dP / P
    if D1 is None:
        mac = mod * (ONE + acc.w * y / freq)
    else:
        mac = D1 / (Decimal(freq) * P)
    return PriceResult(
        clean=P - acc.accrued, dirty=P, accrued=acc.accrued, yield_=y,
        macaulay=mac, modified=mod, convexity=d2P / P, dv01=-dP / 10000,
        w=acc.w, n_coupons=len(flows),
    )


@deterministic
def yield_from_clean(bond: Bond, settle: date, clean: Decimal) -> Decimal:
    if clean <= 0:
        raise ValueError("clean price must be positive")
    acc = accrual(bond, settle)
    flows = _flows(bond, acc)
    target = clean + acc.accrued
    freq = bond.frequency
    f = Decimal(freq)
    floor = -f / (acc.w if len(flows) == 1 else ONE)
    lo = max(Decimal("-0.5"), floor * Decimal("0.5"))
    hi = Decimal("1")
    for _ in range(12):
        if _pv(flows, acc.w, hi, freq)[0] <= target:
            break
        hi *= 2
    else:
        raise SolverError("price too low to bracket a yield")
    for _ in range(40):
        if _pv(flows, acc.w, lo, freq)[0] >= target:
            break
        lo = (lo + floor) / 2
    else:
        raise SolverError("price too high to bracket a yield")
    fn = lambda y: ((lambda r: (r[0] - target, r[1]))(_pv(flows, acc.w, y, freq)))
    x0 = bond.coupon_rate if bond.coupon_rate > 0 else Decimal("0.05")
    return rtsafe(fn, lo, hi, x0, decreasing=True)
