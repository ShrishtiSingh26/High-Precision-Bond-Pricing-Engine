"""CLI:  python -m bondengine {run,demo,bench}"""
from __future__ import annotations

import argparse
import json
import os
import platform
import statistics
import sys
import time
from datetime import date
from decimal import Decimal

from . import __version__
from .engine import (build_demand, canonical, digest, load_json, parse_bond, parse_curve, run_batch)
from .pricing import price_from_yield, yield_from_clean
from .sample import SETTLE, sample_curve, sample_demand, sample_instruments


def _write(path: str, results: list) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(canonical(results))


def cmd_run(a) -> int:
    insts = load_json(a.input)
    curve = parse_curve(load_json(a.curve)) if a.curve else None
    demand = build_demand(load_json(a.demand)) if a.demand else None
    t0 = time.perf_counter()
    res = run_batch(insts, curve, demand, Decimal(a.max_markup_bps), a.workers)
    dt = time.perf_counter() - t0
    _write(a.out, res)
    ok = sum(r["status"] == "ok" for r in res)
    print(f"priced {ok}/{len(res)} ok in {dt:.2f}s ({len(res) / dt:,.0f}/s) -> {a.out}")
    print(f"sha256 {digest(res)}")
    return 0


def cmd_demo(a) -> int:
    base = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data")
    a.input, a.curve = os.path.join(base, "sample_instruments.json"), os.path.join(base, "sample_curve.json")
    a.demand, a.out = os.path.join(base, "sample_demand.json"), os.environ.get("OUT", "out/results.json")
    a.max_markup_bps, a.workers = "50", 1
    rc = cmd_run(a)
    res = json.load(open(a.out))
    print("first 3 results:")
    for r in res[:3]:
        print("  ", r)
    return rc


def _pct(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(len(xs) * p))]


def cmd_bench(a) -> int:
    insts = sample_instruments(a.n, seed=1, with_prices=True)
    bonds = [parse_bond(i) for i in insts]
    curve = parse_curve(sample_curve())
    ys = [Decimal("0.045")] * len(bonds)
    for b in bonds:  # warm the schedule cache; schedule build is measured separately below
        price_from_yield(b, SETTLE, ys[0])
    lat_p, lat_y = [], []
    for b in bonds:
        t = time.perf_counter_ns(); r = price_from_yield(b, SETTLE, Decimal("0.045")); lat_p.append(time.perf_counter_ns() - t)
        t = time.perf_counter_ns(); yield_from_clean(b, SETTLE, r.clean); lat_y.append(time.perf_counter_ns() - t)
    t = time.perf_counter(); res1 = run_batch(insts, curve, None, workers=1); e2e = time.perf_counter() - t
    t = time.perf_counter(); res2 = run_batch(insts, curve, None, workers=1); e2e2 = time.perf_counter() - t
    out = {
        "version": __version__, "python": platform.python_version(), "platform": platform.platform(),
        "cpus": os.cpu_count(), "n_bonds": a.n, "settlement": SETTLE.isoformat(), "seed": 1,
        "price_from_yield_us": {"p50": _pct(lat_p, .5) / 1e3, "p99": _pct(lat_p, .99) / 1e3, "max": max(lat_p) / 1e3},
        "yield_from_price_us": {"p50": _pct(lat_y, .5) / 1e3, "p99": _pct(lat_y, .99) / 1e3, "max": max(lat_y) / 1e3},
        "price_per_sec_single_core": 1e9 / statistics.mean(lat_p),
        "yield_solve_per_sec_single_core": 1e9 / statistics.mean(lat_y),
        "e2e_batch_incl_curve_and_zspread_per_sec": a.n / e2e,
        "e2e_batch_second_run_per_sec": a.n / e2e2,
        "deterministic_repeat": digest(res1) == digest(res2),
        "errors": sum(r["status"] != "ok" for r in res1),
    }
    os.makedirs("benchmarks", exist_ok=True)
    json.dump(out, open("benchmarks/results.json", "w"), indent=2, sort_keys=True)
    print(json.dumps(out, indent=2, sort_keys=True))
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="bondengine")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run"); r.set_defaults(fn=cmd_run)
    r.add_argument("--input", required=True); r.add_argument("--curve"); r.add_argument("--demand")
    r.add_argument("--out", default="out/results.json"); r.add_argument("--workers", type=int, default=1)
    r.add_argument("--max-markup-bps", default="50")
    d = sub.add_parser("demo"); d.set_defaults(fn=cmd_demo)
    b = sub.add_parser("bench"); b.set_defaults(fn=cmd_bench); b.add_argument("--n", type=int, default=2000)
    g = sub.add_parser("gen-data"); g.add_argument("--n", type=int, default=2000)
    g.set_defaults(fn=lambda a: (
        [json.dump(obj, open(os.path.join("data", f), "w"), indent=1) for f, obj in
         (("sample_instruments.json", sample_instruments(a.n)), ("sample_curve.json", sample_curve()),
          ("sample_demand.json", sample_demand()))], 0)[1])
    a = p.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
