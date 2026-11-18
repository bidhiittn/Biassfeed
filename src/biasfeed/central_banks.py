"""Central-bank plumbing and cross-bank analytics (file 03 A/B): net liquidity, funding stress, stance, differentials, carry-unwind risk."""
from __future__ import annotations

from collections.abc import Sequence


def net_liquidity(reserves: float, rrp: float, tga: float) -> float:
    return reserves + rrp - tga


def ema(xs: Sequence[float], span: int) -> list[float]:
    a, out = 2 / (span + 1), []
    for x in xs:
        out.append(x if not out else a * x + (1 - a) * out[-1])
    return out


def liquidity_impulse(net_series: Sequence[float], n: int = 20, span: int = 10) -> float:
    """Change over n observations of the EMA-smoothed net liquidity (reserves + ON RRP - TGA), same units as the input."""
    if len(net_series) <= n:
        raise ValueError("need more than n observations")
    sm = ema(net_series, span)
    return sm[-1] - sm[-1 - n]


def funding_stress(sofr: float, iorb: float, watch_bp: float = 3.0, stress_bp: float = 8.0) -> dict:
    spread = (sofr - iorb) * 100
    return {"spread_bp": round(spread, 2), "level": "stress" if spread >= stress_bp else "watch" if spread >= watch_bp else "normal"}


def stance(rate_changes_bp_6m: Sequence[float]) -> str:
    t = sum(rate_changes_bp_6m)
    return "tightening" if t >= 25 else "easing" if t <= -25 else "hold"


def rate_differential(us_nominal: float, foreign_nominal: float, us_infl_exp: float, foreign_infl_exp: float) -> dict:
    return {"nominal": us_nominal - foreign_nominal, "real": (us_nominal - us_infl_exp) - (foreign_nominal - foreign_infl_exp)}


def boj_carry_unwind_flag(usdjpy_vol20_z: float, jgb10y_chg_10d_bp: float, usdjpy_chg_10d_pct: float) -> bool:
    """Carry-unwind risk: vol spike + JGB yields up + yen appreciating together (all three required)."""
    return usdjpy_vol20_z > 1.5 and jgb10y_chg_10d_bp > 15 and usdjpy_chg_10d_pct < -3.0


def global_net_liquidity_usd(fed: float, ecb_eur: float, boj_jpy: float, eurusd: float, usdjpy: float) -> float:
    """Sum of central bank balance sheets in USD (inputs in each bank's own units)."""
    return fed + ecb_eur * eurusd + boj_jpy / usdjpy


def lender_of_last_resort_flag(standing_repo_usage: float, discount_window_usage: float, repo_thresh: float = 10e9, dw_thresh: float = 5e9) -> list[str]:
    out = []
    if standing_repo_usage >= repo_thresh:
        out.append("standing_repo_heavy")
    if discount_window_usage >= dw_thresh:
        out.append("discount_window_heavy")
    return out
