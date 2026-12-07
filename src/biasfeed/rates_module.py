"""T5 rates: how much policy tightening/easing is priced, curve shape, cross-CB synchronization."""
from __future__ import annotations

import datetime as dt
import statistics

HIKE_SIZE = 0.25  # percentage points per standard move


def hikes_priced(implied_rate: float, r0: float) -> float:
    """Number of 25bp moves priced into a meeting's implied rate (negative = cuts)."""
    return (implied_rate - r0) / HIKE_SIZE


def path_summary(r0: float, meetings: list[tuple[dt.date, float]]) -> dict:
    """Total priced move to the last meeting plus the peak (largest |bp|) along the path."""
    if not meetings:
        raise ValueError("no meetings")
    ms = sorted(meetings)
    bps = [(d, 100.0 * (r - r0)) for d, r in ms]
    peak_d, peak_bp = max(bps, key=lambda x: abs(x[1]))
    total = bps[-1][1]
    return {"total_bp": total, "hikes": total / (100.0 * HIKE_SIZE), "peak_bp": peak_bp,
            "peak_date": peak_d, "terminal_date": ms[-1][0]}


def curve_shape(y2: float, y10: float, y30: float) -> dict[str, float]:
    """Slopes in basis points from yields quoted in percent."""
    return {"s2s10_bp": 100.0 * (y10 - y2), "s10s30_bp": 100.0 * (y30 - y10)}


def synchronized(grid: dict[str, float | None], threshold: float = 0.5) -> bool:
    """True when at least two central banks price moves of the same sign, each >= threshold hikes."""
    vals = [v for v in grid.values() if v is not None]
    if len(vals) < 2:
        return False
    return all(v >= threshold for v in vals) or all(v <= -threshold for v in vals)


def repricing_driver_z(history_bp_changes: list[float], latest_bp_change: float) -> float:
    """Robust z of the CHANGE in total bp priced (not the level); 0 until 20 observations exist."""
    if len(history_bp_changes) < 20:
        return 0.0
    med = statistics.median(history_bp_changes)
    mad = statistics.median(abs(v - med) for v in history_bp_changes)
    if mad == 0:
        return 0.0
    return max(-3.0, min(3.0, (latest_bp_change - med) / (1.4826 * mad)))
