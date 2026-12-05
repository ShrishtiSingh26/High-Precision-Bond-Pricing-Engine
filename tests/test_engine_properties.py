import json
from datetime import date, timedelta
from decimal import Decimal

from hypothesis import HealthCheck, given, settings, strategies as st

from bondengine.calendars import BDC, get_calendar
from bondengine.daycount import DayCount
from bondengine.engine import canonical, digest, price_one, run_batch
from bondengine.instruments import Bond
from bondengine.pricing import price_from_yield, yield_from_clean
from bondengine.sample import sample_curve, sample_instruments
from bondengine.engine import parse_curve
from bondengine.schedule import build_schedule

D = Decimal
SET = settings(max_examples=120, deadline=None, suppress_health_check=[HealthCheck.too_slow])


@st.composite
def bonds_and_settle(draw):
    dated = date(2015, 1, 1) + timedelta(days=draw(st.integers(0, 3000)))
    mat = dated + timedelta(days=draw(st.integers(200, 9000)))
    b = Bond("P", D(draw(st.integers(0, 120))) / 1000, mat, dated, draw(st.sampled_from([1, 2, 4, 12])),
             draw(st.sampled_from(list(DayCount))), draw(st.sampled_from(list(BDC))),
             get_calendar(draw(st.sampled_from(["WEEKENDS", "US_SIMPLE"]))), draw(st.booleans()))
    settle = dated + timedelta(days=draw(st.integers(0, (mat - dated).days - 1)))
    return b, settle


@SET
@given(bonds_and_settle(), st.integers(-5, 250))
def test_core_invariants(bs, ybp):
    b, s = bs
    y = D(ybp) / 1000
    r = price_from_yield(b, s, y)
    assert r.clean + r.accrued == r.dirty                      # price identity
    assert r.accrued >= 0 and r.dirty > 0
    assert 0 < r.w <= 1
    assert r.modified > 0 and r.convexity > 0
    sched = build_schedule(b)
    assert sched[-1].accrual_end == b.maturity
    assert all(p.accrual_end > p.accrual_start for p in sched)
    assert all(a.accrual_end == c.accrual_start for a, c in zip(sched, sched[1:]))
    assert all(b.calendar.is_business_day(p.pay_date) for p in sched if b.bdc is not BDC.UNADJUSTED)
    # monotone in yield, and exact round trip through the solver
    assert price_from_yield(b, s, y + D("0.0001")).dirty < r.dirty
    if r.n_coupons > 1 or r.w > D("0.05"):
        assert abs(yield_from_clean(b, s, r.clean) - y) < D("1e-15")


@SET
@given(bonds_and_settle())
def test_par_at_coupon_yield_icma(bs):
    """ACT/ACT ICMA: every regular coupon is exactly c/f, so price == 100 at y == c on a coupon date."""
    b, _ = bs
    b = Bond(b.bond_id, b.coupon_rate, b.maturity, b.dated_date, b.frequency, DayCount.ACT_ACT_ICMA,
             BDC.UNADJUSTED, b.calendar, b.eom)
    sch = build_schedule(b)
    if len(sch) < 2 or b.coupon_rate == 0:
        return
    s = sch[0].accrual_end
    r = price_from_yield(b, s, b.coupon_rate)
    assert abs(r.dirty - 100) < D("1e-9")


def test_determinism_and_order_stability():
    insts = sample_instruments(150, seed=3)
    curve = parse_curve(sample_curve())
    a, b = run_batch(insts, curve), run_batch(insts, curve)
    assert canonical(a) == canonical(b) and digest(a) == digest(b)
    assert [r["id"] for r in a] == [i["id"] for i in insts]
    assert run_batch(insts, curve, workers=2) == a             # parallel == serial, bit for bit


def test_adversarial_inputs_are_isolated():
    good = sample_instruments(1)[0]
    bad = [
        {"id": "no-mode", **{k: v for k, v in good.items() if k not in ("yield", "clean_price", "z_spread")}},
        {**good, "id": "two-modes", "yield": "0.05", "clean_price": "100"},
        {**good, "id": "bad-date", "settlement": "2026-13-45", "yield": "0.05"},
        {**good, "id": "past-maturity", "settlement": "2099-01-01", "yield": "0.05"},
        {**good, "id": "neg-price", "clean_price": "-5", "yield": None} if False else {**good, "id": "neg-price", "clean_price": "-5"},
        {**good, "id": "absurd-price", "clean_price": "1e-30"},
        {**good, "id": "bad-freq", "frequency": 5, "yield": "0.05"},
        {**good, "id": "junk-field", "coupon": "abc", "yield": "0.05"},
        {"id": "empty"},
        {**good, "id": "no-curve-z", "z_spread": "0.01"},
    ]
    res = run_batch(bad + [{**good, "id": "ok", "yield": "0.05", **{k: good[k] for k in ()}}][:-1] + [
        {k: v for k, v in good.items() if k not in ("clean_price", "z_spread")} | {"id": "ok", "yield": "0.05"}])
    assert [r["status"] for r in res[:-1]] == ["error"] * len(bad)
    assert res[-1]["status"] == "ok"


def test_hardcoding_guard_outputs_change_with_inputs():
    base = {k: v for k, v in sample_instruments(1)[0].items() if k not in ("clean_price", "z_spread")}
    p = [price_one({**base, "yield": y})["clean"] for y in ("0.03", "0.04", "0.05")]
    assert len(set(p)) == 3 and p[0] > p[1] > p[2]
