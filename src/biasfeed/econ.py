"""Economic data analysis (file 03 C/D): surprises, surprise index, Sahm rule, curve recession probability, regimes, decomposition."""
from __future__ import annotations

import math
import statistics
from collections.abc import Sequence

from .engine import Regime


def surprise_z(actual: float, consensus: float, hist_surprises: Sequence[float], window: int = 36, min_n: int = 8) -> float | None:
    h = list(hist_surprises)[-window:]
    if len(h) < min_n:
        return None
    sd = statistics.pstdev(h)
    return None if sd == 0 else max(-5.0, min(5.0, (actual - consensus) / sd))


def surprise_index(events: Sequence[tuple[float, float]], half_life_days: float = 45.0) -> float:
    """events: (days_ago, surprise_z). Exponentially weighted mean surprise (Citi-style)."""
    num = den = 0.0
    for age, z in events:
        w = 0.5 ** (age / half_life_days)
        num += w * z
        den += w
    return num / den if den else 0.0


def sahm_rule(unrate: Sequence[float]) -> dict:
    """3m average unemployment minus the minimum 3m average of the prior 12 months. Flag >= 0.5pp (a flag, not a call)."""
    if len(unrate) < 15:
        raise ValueError("need 15 monthly observations")
    avg3 = [sum(unrate[i - 2: i + 1]) / 3 for i in range(2, len(unrate))]
    gap = avg3[-1] - min(avg3[-13:-1])
    return {"gap_pp": round(gap, 3), "triggered": gap >= 0.5}


def _phi(x: float) -> float:
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def estrella_mishkin(spread_3m10y_pp: float) -> float:
    """12-month-ahead recession probability from the 3m10y spread (NY Fed probit coefficients)."""
    return _phi(-0.5333 - 0.6330 * spread_3m10y_pp)


def curve_move(d2y_bp: float, d10y_bp: float) -> str:
    """bull/bear steepener/flattener from changes in 2y and 10y yields (bp)."""
    spread = d10y_bp - d2y_bp
    if abs(spread) < 1e-9:
        return "parallel"
    bull = (d2y_bp + d10y_bp) < 0
    return f"{'bull' if bull else 'bear'}_{'steepener' if spread > 0 else 'flattener'}"


def inflation_regime(exp_5y5y: float, umich_long_run: float, supercore_3m_ann: float) -> str:
    if exp_5y5y > 3.0 or umich_long_run > 4.0:
        return "unanchored"
    if supercore_3m_ann >= 3.5 or exp_5y5y > 2.5:
        return "upside-biased"
    return "anchored"


def decompose(components: Sequence[tuple[str, float, float]]) -> dict:
    """components: (name, weight, 3m annualized change). Returns contributions and the supercore (services ex-shelter) rate."""
    contrib = {n: w * c for n, w, c in components}
    sc = [(w, c) for n, w, c in components if n == "supercore"]
    return {"contributions": contrib, "total": sum(contrib.values()), "supercore": sc[0][1] if sc else None}


def quadrant(g: float, i: float) -> str:
    return {(True, False): "goldilocks", (True, True): "reflation", (False, True): "stagflation", (False, False): "deflation_scare"}[(g >= 0, i >= 0)]


def regime(g: float, i: float, stock_bond_corr_sign: int, clarity: float | None = None) -> Regime:
    """Engine regime from growth/inflation impulses. Clarity defaults to distance from the quadrant boundaries."""
    c = clarity if clarity is not None else max(0.3, min(1.0, 0.4 + 0.3 * (abs(g) + abs(i))))
    return Regime(quadrant(g, i), 1 if stock_bond_corr_sign >= 0 else -1, c)


def growth_impulse(nowcast_rev_z: float, claims_trend_z: float, ism_orders_z: float) -> float:
    return (nowcast_rev_z - claims_trend_z + ism_orders_z) / 3.0


def inflation_impulse(core_3m_z: float, expectations_z: float) -> float:
    return (core_3m_z + expectations_z) / 2.0
