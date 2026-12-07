"""Deterministic bias engine v1 (file 04). Pure functions on a typed FeatureVector.

Direction, composite and conviction come from here; the language model never changes them.
Initial betas are doctrine priors, to be shrink-estimated walk-forward (file 08). Not calibrated.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import statistics
from dataclasses import dataclass, field
from pathlib import Path

import yaml

DEFAULT_CONFIG = Path(__file__).resolve().parents[2] / "config" / "engine.yaml"


def load_config(path: str | Path = DEFAULT_CONFIG) -> dict:
    return yaml.safe_load(Path(path).read_text())


def robust_z(value: float, history: list[tuple[dt.datetime, float]], cutoff: dt.datetime, lookback: int = 504) -> float:
    """z = clip((x - median)/(1.4826*MAD), -3, 3) using ONLY history observed at or before cutoff."""
    vals = [v for t, v in sorted(history) if t <= cutoff][-lookback:]
    if len(vals) < 20:
        return 0.0
    med = statistics.median(vals)
    mad = statistics.median(abs(v - med) for v in vals)
    if mad == 0:
        return 0.0
    return max(-3.0, min(3.0, (value - med) / (1.4826 * mad)))


@dataclass(frozen=True)
class Regime:
    quadrant: str = "goldilocks"  # goldilocks | reflation | stagflation | deflation_scare
    stock_bond_corr_sign: int = 1  # +1 inflation/rates-shock regime, -1 growth-shock regime
    clarity: float = 1.0  # 1 - regime_entropy


@dataclass(frozen=True)
class DriverInput:
    name: str
    z: float  # normalized, clipped to [-3, 3]; + = driver "up" (e.g. real yield up, hot surprise)
    observed_at: dt.datetime  # must be <= evidence_cutoff


@dataclass(frozen=True)
class FeatureVector:
    instrument: str
    horizon: str
    evidence_cutoff: dt.datetime
    drivers: tuple[DriverInput, ...]
    regime: Regime = Regime()
    data_quality: float = 1.0  # 1.0 healthy, <= 0.6 when a critical series is stale
    event_density_high: bool = False  # FOMC/CPI/NFP in window and not yet printed at cutoff
    conflicting_event_ahead: bool = False
    major_data_at_0830: bool = False
    fragility: float = 0.0  # [0,1] financial fragility (history.fragility_index); dampens bullish conviction only
    confirmation: float = 1.0  # cross-asset conviction multiplier in [0.8, 1.0] (crossasset.conviction_multiplier)
    crowding: float = 1.0  # positioning dampener, 0.8 at COT extremes (positioning.cot_dampener)


@dataclass
class BiasResult:
    instrument: str
    horizon: str
    composite: float
    direction: str
    conviction_score: float
    conviction_label: str
    p_correct: float | None
    calibration_status: str
    contributions: dict
    pillar_contributions: dict
    invalidations: list
    caps_applied: list
    engine_version: str
    inputs_hash: str = ""
    raw_label: str = "low"
    meta: dict = field(default_factory=dict)


def _beta(cfg: dict, instrument: str, driver: str, regime: Regime) -> float:
    b = cfg["betas"][instrument][driver]
    if isinstance(b, dict):
        if "pos_corr" in b:
            return float(b["pos_corr"] if regime.stock_bond_corr_sign > 0 else b["neg_corr"])
        return float(b["stagflation"] if regime.quadrant == "stagflation" else b["default"])
    return float(b)


def decay(cutoff: dt.datetime, observed: dt.datetime, half_life_h: float) -> float:
    age_h = (cutoff - observed).total_seconds() / 3600.0
    if age_h < 0:
        raise ValueError("look-ahead: driver observed after evidence cutoff")
    return 0.5 ** (age_h / half_life_h)


def inputs_hash(fv: FeatureVector, cfg: dict) -> str:
    payload = {
        "i": fv.instrument,
        "h": fv.horizon,
        "c": fv.evidence_cutoff.isoformat(),
        "d": sorted((d.name, round(d.z, 9), d.observed_at.isoformat()) for d in fv.drivers),
        "r": [fv.regime.quadrant, fv.regime.stock_bond_corr_sign, fv.regime.clarity],
        "q": fv.data_quality,
        "f": [fv.event_density_high, fv.conflicting_event_ahead, fv.major_data_at_0830, round(fv.fragility, 6)],
        "v": cfg["engine_version"],
    }
    if fv.confirmation != 1.0 or fv.crowding != 1.0:  # keep legacy hashes stable when unused
        payload["x"] = [round(fv.confirmation, 6), round(fv.crowding, 6)]
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def label_for(score: float, cfg: dict) -> str:
    e = cfg["label_edges"]
    return "low" if score < e["low"] else "medium" if score < e["medium"] else "high"


_ORDER = {"low": 0, "medium": 1, "high": 2}


def run_engine(
    fv: FeatureVector,
    cfg: dict | None = None,
    *,
    n_reports_for_model: int = 0,
    calibrated_bucket_n: int = 0,
) -> BiasResult:
    cfg = cfg or load_config()
    h = fv.horizon
    hw, hl, tau = cfg["horizon_weights"][h], cfg["half_life_hours"][h], cfg["tau"][h]
    contribs: dict[str, float] = {}
    pillars: dict[str, float] = {}
    unit_effect: dict[str, float] = {}
    for d in fv.drivers:
        pillar = cfg["drivers"][d.name]
        w = hw.get(pillar, 0.0)
        dec = decay(fv.evidence_cutoff, d.observed_at, hl)
        beta = _beta(cfg, fv.instrument, d.name, fv.regime)
        unit = beta * w * dec / 3.0  # z in [-3,3] -> [-1,1]
        c = unit * max(-3.0, min(3.0, d.z))
        contribs[d.name] = contribs.get(d.name, 0.0) + c
        unit_effect[d.name] = unit_effect.get(d.name, 0.0) + unit
        pillars[pillar] = pillars.get(pillar, 0.0) + c
    s_raw = sum(contribs.values())
    s = max(-1.0, min(1.0, s_raw))
    direction = "bullish" if s >= tau else "bearish" if s <= -tau else "neutral"

    total_abs = sum(abs(v) for v in contribs.values())
    sign = 1 if s > 0 else -1 if s < 0 else 0
    if direction == "neutral":
        agree = 1.0
        strength = max(0.0, 1.0 - abs(s) / tau)
    else:
        same = sum(abs(v) for v in contribs.values() if v * sign > 0)
        agree = same / total_abs if total_abs else 0.0
        top2 = sorted(pillars.values(), key=abs, reverse=True)[:2]
        if len(top2) == 2 and top2[0] * top2[1] < 0:
            agree *= 0.8
        sref = cfg["s_ref"][h] if isinstance(cfg["s_ref"], dict) else cfg["s_ref"]
        strength = abs(s) / sref
    damp = 0.5 if fv.event_density_high else 1.0
    frag_damp = 1.0
    if direction == "bullish" and fv.fragility > 0.6:  # bubbles are poor timing tools: dampen conviction, never flip direction
        frag_damp = 1.0 - 0.3 * min(1.0, (fv.fragility - 0.6) / 0.4)
    score = 100.0 * max(0.0, min(1.0, strength * agree * fv.regime.clarity * damp * frag_damp * fv.confirmation * fv.crowding * fv.data_quality))
    label = label_for(score, cfg)
    raw_label = label

    caps: list[str] = []
    if frag_damp < 1.0:
        caps.append("fragility_dampener")

    def cap(to: str, why: str) -> None:
        nonlocal label
        if _ORDER[label] > _ORDER[to]:
            label = to
        caps.append(why)

    if direction != "neutral" and fv.confirmation < 0.9:
        cap("medium", "cross_asset_divergence")
    if direction != "neutral" and fv.crowding < 1.0:
        cap("medium", "crowded_positioning")
    if direction == "neutral":
        cap(cfg["caps"]["neutral_max_label"], "neutral_max_medium")
    if fv.conflicting_event_ahead:
        cap("medium", "conflicting_event_ahead")
    if fv.data_quality <= 0.6:
        cap("low", "degraded_data")
    if n_reports_for_model < cfg["caps"]["calibration_min_reports"]:
        cap("medium", "new_model_first_reports")
    if calibrated_bucket_n < cfg["caps"]["calibration_min_bucket_n"]:
        cap("medium", "calibrating_high_locked")
    if h == "overnight" and fv.major_data_at_0830:
        cap("medium", "major_data_at_0830")

    inval = []
    for name, _c in sorted(contribs.items(), key=lambda kv: abs(kv[1]), reverse=True)[:2]:
        u = unit_effect[name]
        if direction != "neutral" and u != 0:
            need = -(abs(s_raw) - tau + 1e-6) * sign  # change in S required to reach the neutral zone
            inval.append({"driver": name, "delta_z_to_neutral": round(need / u, 6)})

    res = BiasResult(
        instrument=fv.instrument,
        horizon=h,
        composite=s,
        direction=direction,
        conviction_score=score,
        conviction_label=label,
        p_correct=None,
        calibration_status="calibrating" if calibrated_bucket_n < cfg["caps"]["calibration_min_bucket_n"] else "calibrated",
        contributions=contribs,
        pillar_contributions=pillars,
        invalidations=inval,
        caps_applied=caps,
        engine_version=cfg["engine_version"],
        inputs_hash=inputs_hash(fv, cfg),
        raw_label=raw_label,
    )
    return res


def should_publish_update(prev_direction: str, new_s: float, tau: float, margin: float, updates_so_far: int, max_updates: int = 3) -> bool:
    """Hysteresis (file 04 s8): flip only if S crosses the opposite threshold by `margin`; cap updates per window."""
    if updates_so_far >= max_updates:
        return False
    if prev_direction == "bullish":
        return new_s <= -(tau + margin) or abs(new_s) < tau - margin
    if prev_direction == "bearish":
        return new_s >= tau + margin or abs(new_s) < tau - margin
    return abs(new_s) >= tau + margin


def sign_of(x: float) -> int:
    return int(math.copysign(1, x)) if x else 0
