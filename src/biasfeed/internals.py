"""T8 equity internals: price vs earnings ratio divergence, drawdowns, correlation breaks."""
from __future__ import annotations

import math


def _pct_change(series: list[float], lookback: int) -> float:
    if len(series) <= lookback or series[-lookback - 1] == 0:
        raise ValueError("series too short for lookback")
    return 100.0 * (series[-1] / series[-lookback - 1] - 1.0)


def ratio_divergence(price_ratio: list[float], eps_ratio: list[float], lookback: int = 60,
                     tol_pp: float = 2.0) -> str:
    """Compare the lookback change in a relative price ratio with the change in the EPS ratio.

    cheapening: price lagged earnings by >= tol (price - eps <= -tol); richening: the reverse.
    """
    gap = _pct_change(price_ratio, lookback) - _pct_change(eps_ratio, lookback)
    return "cheapening" if gap <= -tol_pp else "richening" if gap >= tol_pp else "aligned"


def drawdown_pct(peak: float, last: float) -> float:
    return 100.0 * (last / peak - 1.0)


def _corr(x: list[float], y: list[float]) -> float | None:
    n = len(x)
    mx, my = sum(x) / n, sum(y) / n
    sx = math.sqrt(sum((a - mx) ** 2 for a in x))
    sy = math.sqrt(sum((b - my) ** 2 for b in y))
    return None if sx == 0 or sy == 0 else sum((a - mx) * (b - my) for a, b in zip(x, y)) / (sx * sy)


def corr_break(x: list[float], y: list[float], window: int = 30, jump: float = 0.4) -> bool:
    """True when the latest-window correlation moved >= `jump` or flipped sign vs the prior window."""
    if len(x) != len(y) or len(x) < 2 * window:
        raise ValueError("need two full aligned windows")
    now = _corr(x[-window:], y[-window:])
    before = _corr(x[-2 * window:-window], y[-2 * window:-window])
    if now is None or before is None:
        return False  # undefined is not a break
    return abs(now - before) >= jump or (now * before < 0)


def internals_driver_z(divergence: str, broke: bool) -> float:
    """+ = supportive internals. cheapening +0.5, richening -0.5, correlation break -1.0 (prior)."""
    z = {"cheapening": 0.5, "richening": -0.5}.get(divergence, 0.0) - (1.0 if broke else 0.0)
    return max(-3.0, min(3.0, z))
