"""6-axis regime read: band each axis, then take the first matching rule. Pure, config-driven."""
from __future__ import annotations

from .config import MapConfig

AXES = ("growth", "inflation", "policy", "liquidity", "credit", "geopolitics")


def band(value: float | None, th: dict) -> str:
    if value is None:
        return "unknown"
    return "low" if value < th["low"] else "high" if value > th["high"] else "mid"


def classify(values: dict[str, float | None], cfg: MapConfig) -> dict:
    """Missing axes are 'unknown' (never zero-filled); too few known axes -> 'Insufficient data'."""
    rg = cfg.regimes
    bands = {a: band(values.get(a), rg["axes"][a]) for a in AXES}
    known = sum(1 for b in bands.values() if b != "unknown")
    if known < rg["min_known_axes"]:
        return {"name": "Insufficient data", "bands": bands, "rule_index": None, "known_axes": known}
    for i, rule in enumerate(rg["rules"]):
        if all(bands.get(ax) in allowed for ax, allowed in rule["when"].items()):
            return {"name": rule["name"], "bands": bands, "rule_index": i, "known_axes": known}
    return {"name": "Insufficient data", "bands": bands, "rule_index": None, "known_axes": known}
