from datetime import date
from decimal import Decimal

import pytest

from bondengine.calendars import BDC
from bondengine.daycount import DayCount
from bondengine.instruments import Bond


@pytest.fixture
def bond10():
    return Bond("T", Decimal("0.05"), date(2036, 1, 15), date(2026, 1, 15), 2, DayCount.D30_360_US, BDC.UNADJUSTED)


@pytest.fixture(autouse=True)
def engine_decimal_context():
    """Run tests under the engine's 34-digit context so test arithmetic is not re-rounded."""
    from decimal import localcontext
    from bondengine.pricing import CTX
    with localcontext(CTX):
        yield
