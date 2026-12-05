"""Safeguarded Newton-bisection root finder (Decimal)."""
from __future__ import annotations

from decimal import Decimal
from typing import Callable

Fn = Callable[[Decimal], tuple]   # x -> (f(x), f'(x))


class SolverError(ValueError):
    pass


def rtsafe(fn: Fn, lo: Decimal, hi: Decimal, x0: Decimal,
           tol: Decimal = Decimal("1e-18"), max_iter: int = 200,
           decreasing: bool = False) -> Decimal:
    """Find a root of fn in [lo, hi]. Never leaves the bracket.

    decreasing=True: caller guarantees fn is strictly decreasing and that fn(lo) >= 0 >= fn(hi)
    (checked by the caller), so the two end-point evaluations are skipped.
    """
    if decreasing:
        lo_positive = True
    else:
        flo, _ = fn(lo)
        fhi, _ = fn(hi)
        if flo == 0:
            return lo
        if fhi == 0:
            return hi
        if (flo > 0) == (fhi > 0):
            raise SolverError("root not bracketed")
        lo_positive = flo > 0
    x = min(max(x0, lo), hi)
    for _ in range(max_iter):
        f, df = fn(x)
        if f == 0:
            return x
        if (f > 0) == lo_positive:
            lo = x
        else:
            hi = x
        nx = x - f / df if df != 0 else (lo + hi) / 2
        if not (lo < nx < hi):
            nx = (lo + hi) / 2
        if abs(nx - x) < tol:
            return nx
        x = nx
    raise SolverError("no convergence")
