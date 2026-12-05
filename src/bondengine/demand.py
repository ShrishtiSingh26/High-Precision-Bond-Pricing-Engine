"""Price elasticity of demand: estimation from observed trades and quote optimisation.

Demand model: Q(P) = A * P^eps  (constant elasticity). eps is fitted by OLS on
ln Q = ln A + eps * ln P. Typically eps < 0.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from .pricing import deterministic


@dataclass(frozen=True)
class DemandFit:
    epsilon: Decimal
    ln_a: Decimal
    r2: Decimal
    n: int

    @deterministic
    def demand_at(self, price: Decimal) -> Decimal:
        return (self.ln_a + self.epsilon * price.ln()).exp()


@deterministic
def fit_demand(observations: list) -> DemandFit:
    """observations: [(price, quantity)] with positive values and >=2 distinct prices."""
    pts = [(Decimal(p), Decimal(q)) for p, q in observations]
    if len(pts) < 2:
        raise ValueError("need at least 2 observations")
    if any(p <= 0 or q <= 0 for p, q in pts):
        raise ValueError("prices and quantities must be positive")
    xs = [p.ln() for p, _ in pts]
    ys = [q.ln() for _, q in pts]
    n = Decimal(len(pts))
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    if sxx == 0:
        raise ValueError("need at least 2 distinct prices")
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    syy = sum((y - my) ** 2 for y in ys)
    eps = sxy / sxx
    r2 = Decimal(1) if syy == 0 else (sxy * sxy) / (sxx * syy)
    return DemandFit(eps, my - eps * mx, r2, len(pts))


@deterministic
def optimal_ask(fair_clean: Decimal, eps: Decimal, max_markup_bps: Decimal = Decimal(50)) -> Decimal:
    """Lerner/monopoly price with marginal cost = fair clean price, capped by a risk limit.

    Unconstrained optimum: P* = c * eps/(1+eps), which exists only for eps < -1.
    For inelastic demand (eps >= -1) the optimum is unbounded, so the cap applies.
    """
    cap = fair_clean * (1 + max_markup_bps / Decimal(10000))
    if eps >= -1:
        return cap
    return min(fair_clean * eps / (1 + eps), cap)


@deterministic
def yield_elasticity_of_price(modified_duration: Decimal, y: Decimal) -> Decimal:
    """Elasticity of dirty price w.r.t. yield: (dP/dy)(y/P) = -D_mod * y."""
    return -modified_duration * y
