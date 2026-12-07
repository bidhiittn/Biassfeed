"""T6 inflation pipeline: where in the PPI -> CPI -> core cycle are we, and what does it mean for the driver."""
from __future__ import annotations

REGIME_BASE_Z = {"re_accelerating": 1.5, "pass_through": 1.0, "peaking": -0.5, "neutral": 0.0}


def regime_tag(ppi_yoy: float, cpi_yoy: float, core_3m_ann: float, core_3m_prev: float,
               mom_surprise_z: float, trimmed_mom: float, trimmed_mom_prev: float,
               diffusion: float, diffusion_prev: float) -> str:
    """First match wins: re_accelerating, pass_through, peaking, neutral."""
    if core_3m_ann - core_3m_prev >= 0.5 and mom_surprise_z >= 0.5:
        return "re_accelerating"
    if ppi_yoy - cpi_yoy >= 2.0:
        return "pass_through"
    if trimmed_mom < trimmed_mom_prev and diffusion < diffusion_prev:
        return "peaking"
    return "neutral"


def inflation_driver_z(tag: str, mom_surprise_z: float) -> float:
    """base(tag) + 0.5 * surprise z, clipped to +-3. + = hotter inflation (hawkish)."""
    return max(-3.0, min(3.0, REGIME_BASE_Z[tag] + 0.5 * mom_surprise_z))
