"""T2 positioning and forced-flow measures. Pure functions; thresholds are priors, not calibrated.

Leveraged and inverse ETFs both rebalance WITH the market (daily-reset convexity), so a down day
means net selling from both.
"""
from __future__ import annotations

import datetime as dt

# (date, VIX peak). Partly transcribed from a cut-off screenshot: VERIFY before relying on ranks.
VIX_SPIKES_UNVERIFIED: list[tuple[dt.date, float]] = [
    (dt.date(2007, 2, 27), 64.2), (dt.date(2011, 8, 8), 50.0), (dt.date(2018, 2, 5), 115.6),
    (dt.date(2021, 1, 27), 61.6), (dt.date(2021, 11, 26), 54.0), (dt.date(2024, 8, 5), 64.9),
    (dt.date(2024, 12, 18), 74.0), (dt.date(2025, 4, 4), 50.9), (dt.date(2026, 11, 5), 54.6),
]
CONTRARIAN_EXPIRY_SESSIONS = 10


def levered_etf_flow(aum: float, leverage: float, ret: float) -> float:
    """Rebalancing flow = AUM * (L^2 - L) * r. L=3 -> 6, L=-1 -> 2, L=2 -> 2; r as a fraction."""
    return aum * (leverage**2 - leverage) * ret


def vix_spike_rank(level: float, table: list[tuple[dt.date, float]] | None = None) -> tuple[int, int]:
    """(rank, n): rank 1 = largest in the table plus this level."""
    levels = [v for _, v in (table or VIX_SPIKES_UNVERIFIED)]
    return 1 + sum(1 for v in levels if v > level), len(levels) + 1


def washout_score(degross_dd_pct: float, forced_flow_bn: float, vix_change_pct: float,
                  gross_lev_pctile: float) -> float:
    """Capitulation score in [-2, 2]; + = washed out (contrarian bullish), - = crowded/complacent."""
    s = 0.0
    s += 1.0 if degross_dd_pct <= -7 else 0.5 if degross_dd_pct <= -5 else -0.5 if degross_dd_pct >= -2 else 0.0
    s += 1.0 if forced_flow_bn <= -40 else 0.5 if forced_flow_bn <= -20 else -0.5 if forced_flow_bn >= 20 else 0.0
    s += 1.0 if vix_change_pct >= 50 else 0.5 if vix_change_pct >= 30 else -0.25 if vix_change_pct <= -20 else 0.0
    s += -0.5 if gross_lev_pctile >= 90 else 0.25 if gross_lev_pctile <= 20 else 0.0
    return max(-2.0, min(2.0, s))


def contrarian_long(degross_dd_pct: float, forced_flow_bn: float, vix_change_pct: float,
                    sessions_since_signal: int = 0) -> bool:
    """All three extremes at once (-7 / -40 / +50); the signal expires after 10 sessions."""
    if sessions_since_signal >= CONTRARIAN_EXPIRY_SESSIONS:
        return False
    return degross_dd_pct <= -7 and forced_flow_bn <= -40 and vix_change_pct >= 50


def cot_dampener(net_pctile: float) -> float:
    """Extreme COT positioning (>=90th or <=10th percentile) dampens conviction to 0.8."""
    return 0.8 if net_pctile >= 90 or net_pctile <= 10 else 1.0


def washout_driver_z(score: float) -> float:
    return max(-3.0, min(3.0, 1.5 * score))
