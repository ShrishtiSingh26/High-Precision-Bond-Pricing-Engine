# Problem: High-Precision Bond Pricing Engine
Candidate Name: Shrishti Singh

Institution & Roll Identifier: Vellore Institute of Technology | 23BAI10114

GitHub Repository Link: https://github.com/ShrishtiSingh26/High-Precision-Bond-Pricing-Engine

Target Commit Hash: 65b47e4be1988a995bfb1921b0bb886b817b8ae2

## 1. Problem Definition
Build a deterministic, high-throughput engine that turns term sheets (coupon, frequency, day count, business-day rules, EOM) plus market data (yield, clean price, zero curve, observed demand) into accrued interest, clean/dirty prices, yields, risk measures and demand-aware quotes, with bit-identical results across runs.
## 2. Solution Approach with Use-Case
A trader/ops user submits a JSON batch; the engine returns one record per instrument:
Validate and parse the term sheet (immutable `Bond`).
Generate the schedule backward from maturity (short first stub, EOM, adjusted pay dates).
Compute accrued and clean/dirty price from yield, yield from price, or price from a curve + z-spread.
Report duration, convexity, DV01, z-spread, price–yield elasticity and an optimal ask.
Trade-offs: `Decimal` over floats (exactness and reproducibility at roughly 10-50x the cost; mitigated by one fractional power per price and analytic derivatives). Standard-library only (zero dependency risk). Per-record error isolation so one bad row never kills a batch.
## 3. User Interface Design
CLI plus JSON in/out (`python -m bondengine run|demo|bench`); stable canonical output with a SHA-256 digest for audit.
## 4. System Architecture & Technical Approach
Dirty price: P(y) = Σ c_k v^(w+k) + R v^(w+n−1), v = 1/(1+y/f), w = days-to-next-coupon / days-in-period. P′ and P″ accumulate in the same loop, so Newton–bisection (`rtsafe`) converges quadratically and never leaves its bracket. Curve: continuous zero rates, linear in r·t (log-linear discount factors). Z-spread: Newton on Σ CF·DF·e^(−zτ).
Demand: constant-elasticity model Q = A·P^ε fitted by log-log OLS; ask = c·ε/(1+ε) (Lerner) for ε < −1, capped by a risk limit in bps (inelastic demand ⇒ cap). Separately reported: dP/dy · y/P = −D_mod·y.
Data structures: frozen hashable dataclasses plus `lru_cache` on schedules, so repeated settlements reuse schedules.
## 5. Invariants, Concurrency & Edge Conditions
Invariants (tests): clean + accrued = dirty; price strictly decreasing in yield; D_mod, convexity > 0; schedules contiguous, ending at maturity, pay dates are business days; par bond at coupon yield (closed-form annuity cross-check, ACT/ACT ICMA property); solver round-trip |Δy| < 1e-15 (property tests) and < 1e-20 (unit tests); duration and convexity match finite differences; fixed 34-digit context regardless of caller; serial and 2-process results are bit-identical.
Edge cases: settlement on a coupon date, single-coupon bond (simple interest), zero coupon (Macaulay = maturity), leap years, Feb end-of-month, stubs, negative yields, absurd prices (`SolverError`, no hang), bad dates/frequencies/modes, missing curve.
Concurrency: pure functions; the batch uses a process pool with order-preserving `map`.
## 6. Empirical Benchmarks & Performance Metrics
Environment: Python 3.12.3, 1 vCPU Linux sandbox, 2,000 seeded synthetic bonds (all 8 day counts, 1/2/4/12 frequencies), settlement 2026-12-07.
price_from_yield: p50 105 µs, p99 442 µs (≈ 8,000/s per core).
yield_from_clean: p50 640 µs, p99 2.9 ms (≈ 1,330/s per core).
Full pipeline, including curve price and z-spread solve per bond: ≈ 165 bonds/s per core.
Repeat-run digest identical; 0 errors. Reproduce with `make bench` (raw numbers in `benchmarks/results.json`).
## 7. Trade-Off Analysis & Scalability Limits
Decimal `exp()` dominates the curve path (profile: ~65% of time); monthly 30-year bonds (360 flows) are the worst case. At 10× scale, remediation: (1) shard by instrument across processes (`--workers`, already order-stable); (2) cache discount factors per pay date across bonds; (3) a float64/NumPy or Rust fast path for screening, with Decimal as the audited final pass; (4) warm schedule cache per issuer. Memory is dominated by the schedule cache (bounded at 4,096 entries).
## 8. AI Assistance Audit Log
Tools: Claude (Anthropic) generated the initial codebase and tests; all code was run, tested and reviewed by me.
Flaw 1: the AI implemented 30/360 US as ISDA "Bond Basis" with no end-of-February rule. A property test (par at coupon yield, monthly EOM bond) priced 100.127, because Feb-28→Mar-31 counted 33 days. Fix: implement the NASD end-of-February rule.
Flaw 2 (the fix): applying that rule unconditionally broke non-EOM schedules (Feb-28→Aug-28 = 178 days). Fix: apply it only if `Bond.eom_effective`; the regression test is `test_eom_monthly_bond_february_coupons_follow_30_360_us`. I also corrected the par property to use ACT/ACT ICMA, where regular coupons are exactly c/f.
Flaw 3: the AI-written tests assumed very large and very small prices were unreachable; the solver correctly priced them, so the tests, not the engine, were wrong.
