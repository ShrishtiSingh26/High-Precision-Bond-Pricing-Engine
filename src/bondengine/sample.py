"""Deterministic synthetic market data (seeded; used for demo, bench and tests)."""
from __future__ import annotations

import random
from datetime import date, timedelta
from decimal import Decimal

from .daycount import DayCount

SETTLE = date(2026, 12, 7)
TENORS = [(0.25, "0.0410"), (0.5, "0.0405"), (1, "0.0398"), (2, "0.0390"), (3, "0.0392"),
          (5, "0.0401"), (7, "0.0412"), (10, "0.0425"), (20, "0.0448"), (30, "0.0440")]


def sample_curve() -> dict:
    return {"valuation_date": SETTLE.isoformat(),
            "points": [{"date": (SETTLE + timedelta(days=round(365.25 * t))).isoformat(), "rate": r}
                       for t, r in TENORS]}


def sample_demand(seed: int = 7, n: int = 40) -> list:
    rng = random.Random(seed)
    obs = []
    for _ in range(n):
        p = 98 + rng.random() * 4
        q = 5000 * (p / 100) ** -3 * (1 + (rng.random() - 0.5) * 0.1)
        obs.append({"price": f"{p:.4f}", "quantity": f"{q:.2f}"})
    return obs


def sample_instruments(n: int, seed: int = 42, with_prices: bool = True) -> list:
    from .engine import parse_bond
    from .pricing import price_from_yield
    rng = random.Random(seed)
    dcs = [d.value for d in DayCount]
    out = []
    for i in range(n):
        years = rng.choice([1, 2, 3, 5, 7, 10, 15, 20, 30]) + rng.randint(0, 11) / 12
        mat = SETTLE + timedelta(days=int(years * 365.25) + rng.randint(0, 27))
        dated = SETTLE - timedelta(days=rng.randint(30, 1800))
        zero = rng.random() < 0.08
        inst = {
            "id": f"BOND{i:05d}",
            "coupon": "0" if zero else f"{rng.randint(4, 72) * 0.125 / 100:.5f}",
            "maturity": mat.isoformat(), "dated": dated.isoformat(),
            "frequency": rng.choice([1, 2, 2, 2, 4, 12]),
            "daycount": rng.choice(dcs),
            "bdc": rng.choice(["FOLLOWING", "MODIFIED_FOLLOWING", "PRECEDING", "UNADJUSTED"]),
            "calendar": rng.choice(["WEEKENDS", "US_SIMPLE"]),
            "eom": rng.random() < 0.5,
            "settlement": SETTLE.isoformat(),
        }
        y = Decimal(f"{0.02 + rng.random() * 0.06:.5f}")
        kind = rng.choice(["yield", "clean_price", "z_spread"])
        if kind == "yield":
            inst["yield"] = str(y)
        elif kind == "z_spread":
            inst["z_spread"] = f"{rng.randint(-20, 250) / 10000:.4f}"
        else:
            clean = price_from_yield(parse_bond(inst), SETTLE, y).clean
            inst["clean_price"] = f"{clean:.4f}"
        out.append(inst)
    return out
