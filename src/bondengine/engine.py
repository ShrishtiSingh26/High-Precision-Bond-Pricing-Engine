"""Batch engine: JSON in -> deterministic JSON out. Errors are isolated per record."""
from __future__ import annotations

import hashlib
import json
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from .calendars import BDC, get_calendar
from .curve import ZeroCurve, price_from_curve, z_spread_from_clean
from .daycount import DayCount
from .demand import DemandFit, fit_demand, optimal_ask, yield_elasticity_of_price
from .instruments import Bond
from .pricing import price_from_yield, yield_from_clean

Q = {"price": Decimal("1e-8"), "yield": Decimal("1e-10"), "risk": Decimal("1e-8")}


def _q(x: Decimal, kind: str) -> str:
    return str(x.quantize(Q[kind], rounding=ROUND_HALF_UP))


def _d(s: Any) -> Decimal:
    return s if isinstance(s, Decimal) else Decimal(str(s))


def parse_bond(r: dict) -> Bond:
    return Bond(
        bond_id=str(r["id"]),
        coupon_rate=_d(r["coupon"]),
        maturity=date.fromisoformat(r["maturity"]),
        dated_date=date.fromisoformat(r["dated"]),
        frequency=int(r.get("frequency", 2)),
        daycount=DayCount(r.get("daycount", "30/360 US")),
        bdc=BDC(r.get("bdc", "MODIFIED_FOLLOWING")),
        calendar=get_calendar(r.get("calendar", "WEEKENDS")),
        eom=bool(r.get("eom", True)),
        redemption=_d(r.get("redemption", 100)),
    )


def parse_curve(c: dict) -> ZeroCurve:
    return ZeroCurve(date.fromisoformat(c["valuation_date"]),
                     [(date.fromisoformat(p["date"]), _d(p["rate"])) for p in c["points"]])


_CTX: dict = {}


def _init(curve: ZeroCurve | None, demand: DemandFit | None, max_markup_bps: Decimal) -> None:
    _CTX.update(curve=curve, demand=demand, cap=max_markup_bps)


def price_one(inst: dict) -> dict:
    out: dict = {"id": str(inst.get("id", "?"))}
    try:
        bond = parse_bond(inst)
        settle = date.fromisoformat(inst["settlement"])
        modes = [k for k in ("yield", "clean_price", "z_spread") if k in inst]
        if len(modes) != 1:
            raise ValueError("exactly one of yield / clean_price / z_spread is required")
        mode, val = modes[0], _d(inst[modes[0]])
        if mode == "yield":
            res = price_from_yield(bond, settle, val)
        elif mode == "clean_price":
            res = price_from_yield(bond, settle, yield_from_clean(bond, settle, val))
        else:
            curve = _CTX.get("curve")
            if curve is None:
                raise ValueError("z_spread pricing requires a curve")
            clean, _, _ = price_from_curve(bond, curve, settle, val)
            res = price_from_yield(bond, settle, yield_from_clean(bond, settle, clean))
        out.update(
            status="ok", clean=_q(res.clean, "price"), dirty=_q(res.dirty, "price"),
            accrued=_q(res.accrued, "price"), yield_=_q(res.yield_, "yield"),
            macaulay=_q(res.macaulay, "risk"), modified=_q(res.modified, "risk"),
            convexity=_q(res.convexity, "risk"), dv01=_q(res.dv01, "risk"),
            price_yield_elasticity=_q(yield_elasticity_of_price(res.modified, res.yield_), "risk"),
        )
        curve = _CTX.get("curve")
        if curve is not None and settle >= curve.valuation_date:
            cc, _, _ = price_from_curve(bond, curve, settle)
            out["curve_clean"] = _q(cc, "price")
            out["z_spread"] = _q(z_spread_from_clean(bond, curve, settle, res.clean), "yield")
        dem = _CTX.get("demand")
        if dem is not None:
            out["ask"] = _q(optimal_ask(res.clean, dem.epsilon, _CTX["cap"]), "price")
    except Exception as e:  # noqa: BLE001 - isolation is the point
        out.update(status="error", error=f"{type(e).__name__}: {e}")
    return out


def run_batch(instruments: list, curve: ZeroCurve | None = None, demand: DemandFit | None = None,
              max_markup_bps: Decimal = Decimal(50), workers: int = 1) -> list:
    if workers <= 1:
        _init(curve, demand, max_markup_bps)
        return [price_one(i) for i in instruments]
    with ProcessPoolExecutor(workers, initializer=_init, initargs=(curve, demand, max_markup_bps)) as ex:
        return list(ex.map(price_one, instruments, chunksize=max(1, len(instruments) // (workers * 8))))


def canonical(results: list) -> str:
    return json.dumps(results, sort_keys=True, separators=(",", ":"))


def digest(results: list) -> str:
    return hashlib.sha256(canonical(results).encode()).hexdigest()


def load_json(path: str) -> Any:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh, parse_float=Decimal)


def build_demand(obs: list | None) -> DemandFit | None:
    return fit_demand([(_d(o["price"]), _d(o["quantity"])) for o in obs]) if obs else None
