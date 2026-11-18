"""Consumer data analysis: composite health, strain flags, real-wage and growth helpers. Inputs are plain series; z-scores are robust."""
from __future__ import annotations

import datetime as dt
from collections.abc import Sequence

from .engine import robust_z

# component -> (weight, sign). Weights sum to 1.
COMPONENTS = {
    "sentiment": (0.10, 1), "inflation_exp_1y": (0.08, -1), "real_pce_3m_ann": (0.18, 1), "retail_control_3m_ann": (0.14, 1),
    "saving_rate": (0.06, 1), "real_disp_income_yoy": (0.14, 1), "card_delinquency_90d": (0.12, -1), "claims_4wk": (0.10, -1),
    "real_wage_growth": (0.08, 1),
}
assert abs(sum(w for w, _ in COMPONENTS.values()) - 1.0) < 1e-9


def ann3m(levels: Sequence[float]) -> float:
    """3-month annualized growth in percent from monthly levels."""
    if len(levels) < 4 or levels[-4] <= 0:
        raise ValueError("need 4 monthly levels")
    return ((levels[-1] / levels[-4]) ** 4 - 1) * 100


def real_wage_growth(nominal_yoy: float, cpi_yoy: float) -> float:
    return nominal_yoy - cpi_yoy


def consumer_health(values: dict[str, float], history: dict[str, Sequence[float]]) -> dict:
    """values/history keyed by COMPONENTS names. Missing components are reported, never zero-filled; weights renormalize."""
    cutoff = dt.datetime(2100, 1, 1, tzinfo=dt.timezone.utc)
    z, missing = {}, []
    for k, (_w, sign) in COMPONENTS.items():
        h = history.get(k)
        if k not in values or not h or len(h) < 20:
            missing.append(k)
            continue
        hist = [(dt.datetime(2000, 1, 1, tzinfo=dt.timezone.utc) + dt.timedelta(days=i), v) for i, v in enumerate(h)]
        z[k] = sign * robust_z(values[k], hist, cutoff)
    wsum = sum(COMPONENTS[k][0] for k in z)
    comp = sum(COMPONENTS[k][0] * v for k, v in z.items()) / wsum / 3.0 if wsum else 0.0
    flags = []
    if values.get("card_delinquency_90d") is not None and z.get("card_delinquency_90d", 0) < -1 and values.get("real_disp_income_yoy", 0) < 0:
        flags.append("credit_strain")
    if values.get("saving_rate", 99) < 3.5 and values.get("real_disp_income_yoy", 0) < 0:
        flags.append("buffer_depleted")
    if z.get("claims_4wk", 0) < -1.5:
        flags.append("labor_cooling")
    return {"score": max(-1.0, min(1.0, comp)), "z": z, "missing": missing, "flags": flags, "coverage": wsum}


def driver_z(score: float) -> float:
    """Map the composite [-1, 1] to the engine's driver scale [-3, 3]."""
    return 3.0 * score
