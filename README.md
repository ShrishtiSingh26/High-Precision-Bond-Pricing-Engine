# Yubi Challenge — High-Precision Bond Pricing Engine

Deterministic, high-throughput bond pricing in pure-stdlib Python (`decimal`, no floats anywhere in the money path).

## One command

```bash
make run          # docker build + run: prices 2,000 sample bonds end-to-end (~15 s)
make local        # same, without docker (needs Python 3.12)
make test         # 59 unit / edge-case / property tests
make bench        # latency + throughput -> benchmarks/results.json
```

## Execution flow

```
JSON instruments ─► parse/validate (instruments.Bond, frozen + hashable)
                 ─► schedule.build_schedule   (backward from maturity, EOM/stub, BDC pay dates; lru_cached)
                 ─► daycount.year_fraction    (7 conventions) ─► coupon amounts
                 ─► pricing.accrual           (accrued, w = fraction of period left)
                 ─► pricing.price_from_yield / yield_from_clean   (street convention, analytic risk)
                 ─► curve.price_from_curve / z_spread_from_clean  (zero curve, log-linear DF)
                 ─► demand.fit_demand / optimal_ask               (price elasticity of demand)
                 ─► engine.run_batch ─► canonical JSON + SHA-256 (errors isolated per record)
```

| Module | Responsibility |
|---|---|
| `daycount.py` | ACT/360, ACT/365F, ACT/ACT ISDA, ACT/ACT ICMA, 30/360 US (with EOM-Feb rule), 30/360 Bond, 30E/360, 30E/360 ISDA |
| `calendars.py` | Weekend + holiday calendars; Following / Mod-Following / Preceding / Unadjusted |
| `schedule.py` | Cash-flow schedule, short first stub, end-of-month rolling |
| `pricing.py` | Price↔yield, accrued, Macaulay/modified duration, convexity, DV01 |
| `curve.py` | Zero curve, curve pricing, z-spread solver |
| `demand.py` | Log-log elasticity fit, Lerner-optimal ask with risk cap, price–yield elasticity |
| `engine.py`, `__main__.py` | Batch pipeline, CLI (`run`, `demo`, `bench`, `gen-data`) |

## CLI

```bash
PYTHONPATH=src python -m bondengine run --input data/sample_instruments.json \
    --curve data/sample_curve.json --demand data/sample_demand.json --out out/results.json --workers 4
```

Each instrument needs `id, coupon, maturity, dated, settlement` and exactly one of `yield | clean_price | z_spread`;
optional `frequency, daycount, bdc, calendar, eom`. Floats in JSON are parsed as exact Decimals.

## Conventions (documented choices)

* Prices are per 100 par. Yield compounding frequency = coupon frequency. Single remaining coupon uses SIFMA simple interest.
* Accrual periods are unadjusted; only payment dates are business-day adjusted. Curve pricing discounts on adjusted pay dates.
* The 30/360 US end-of-February rule is applied only for genuinely end-of-month schedules.
* All math runs in a fixed 34-digit `decimal` context (`pricing.CTX`) independent of the caller's context.
