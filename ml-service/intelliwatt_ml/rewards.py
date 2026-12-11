"""IntelliPoints verified-saving calculation (Listing G.5 / Section 5.8).

    saved  = max(0, baseline_kwh - actual_kwh)
    points = round(saved * 1000 * 0.01)        # 10 points per verified kWh

Only the arithmetic lives here. The server-side verification window, baseline
capture, standby noise floor, idempotency keys and ledger awards are NOT
implemented; the backend wallet therefore awards no points.

Rounding: Python's built-in ``round`` sends exact halves to the even integer
(0.25 kWh -> round(2.5) -> 2). That is the behaviour of the report listing and
the default here. Pass ``rounding="half_up"`` for conventional rounding.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

WH_PER_KWH = 1000
POINTS_PER_WH = 0.01


def saved_energy_kwh(baseline_kwh: float, actual_kwh: float) -> float:
    """Measured reduction in kWh; never negative (no reward and no penalty)."""
    return max(0.0, baseline_kwh - actual_kwh)


def intellipoints(baseline_kwh: float, actual_kwh: float, rounding: str = "half_even") -> int:
    saved = saved_energy_kwh(baseline_kwh, actual_kwh)
    if saved <= 0:
        return 0
    raw = saved * WH_PER_KWH * POINTS_PER_WH
    if rounding == "half_even":
        return int(round(raw))
    if rounding == "half_up":
        return int(Decimal(str(raw)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    raise ValueError("rounding must be 'half_even' or 'half_up'")
