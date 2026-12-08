"""Pure scoring: events x selected assets x country exposure -> country impact, direction, drivers.

Impact_c = 100 * tanh(kappa * sum_e sum_a v_a * w_e * m_e * conf_e * |R(family,channel,class)| * X(a,c) * loc)
Direction uses the same sum without |R| and with the event polarity. Spillover uses PRIMARY scores only.
All coefficients come from config/map/*.yaml; none are hard-coded here.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import statistics
from collections import defaultdict
from collections.abc import Iterable, Sequence

from .config import MapConfig
from .types import FAMILIES, CountryScore, Driver, Family, Horizon, Instrument, Lens, MacroEvent


# ------------------------------------------------------------------ magnitude normalizers (section 5.2)
def _clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, x))


def scheduled_magnitude(z: float, z_cap: float = 3.0) -> float:
    return _clamp(abs(z) / z_cap)


def cb_magnitude(surprise_bp: float, sigma_bp: float, z_cap: float = 3.0) -> float:
    """Central-bank surprise vs OIS-implied, scaled by that bank's historical surprise sigma."""
    if sigma_bp <= 0:
        raise ValueError("sigma_bp must be positive")
    return scheduled_magnitude(surprise_bp / sigma_bp, z_cap)


def _weighted(weights: dict, **inputs: float) -> float:
    return _clamp(sum(weights[k] * _clamp(v) for k, v in inputs.items()))


def cyber_magnitude(cfg: MapConfig, severity: float, systemic_reach: float, market_cap_at_risk: float,
                    sector_criticality: float) -> float:
    return _weighted(cfg.coef["magnitude"]["cyber"], severity=severity, systemic_reach=systemic_reach,
                     market_cap_at_risk=market_cap_at_risk, sector_criticality=sector_criticality)


def geopolitical_magnitude(cfg: MapConfig, escalation: float, trend: float, proximity: float, nuclear_actor: float) -> float:
    return _weighted(cfg.coef["magnitude"]["geopolitical"], escalation=escalation, trend=trend, proximity=proximity,
                     nuclear_actor=nuclear_actor)


def geoeconomic_magnitude(cfg: MapConfig, trade_gdp: float, sector_criticality: float, retaliation: float) -> float:
    c = cfg.coef["magnitude"]["geoeconomic"]
    return _clamp(c["trade_gdp"] * _clamp(trade_gdp / c["trade_gdp_saturation"]) + c["sector_criticality"] * _clamp(sector_criticality)
                  + c["retaliation"] * _clamp(retaliation))


# ------------------------------------------------------------------ time kernels (section 5.3)
def decay_weight(age_h: float, half_life_h: float) -> float:
    return 0.5 ** (age_h / half_life_h)


def horizon_factor(age_h: float, lookback_h: float, structural: bool = False) -> float:
    """Full weight inside the lookback, then max(0.15, L/age); structural events are never aged out."""
    if structural or age_h <= lookback_h:
        return 1.0
    return max(0.15, lookback_h / age_h)


def forward_weight(dt_h: float, forward_h: float, fw: float) -> float:
    """Scheduled events ahead: fw inside the forward window, then fw*F/dt with a floor of 0.1."""
    return fw if dt_h <= forward_h else max(0.1, fw * forward_h / dt_h)


def half_life_for(ev: MacroEvent, cfg: MapConfig) -> float:
    if ev.half_life_h is not None:
        return ev.half_life_h
    sub = cfg.half_lives["subfamily_hours"]
    if ev.subfamily and ev.subfamily in sub:
        return float(sub[ev.subfamily])
    return float(cfg.half_lives["family_hours"][ev.family.value])


def event_weight(ev: MacroEvent, now: dt.datetime, horizon: Horizon, cfg: MapConfig) -> float:
    h = cfg.horizons[horizon.value]
    dt_h = (ev.t_event - now).total_seconds() / 3600.0
    if dt_h > 0:  # in the future
        return forward_weight(dt_h, h["forward_h"], h["forward_weight"]) if ev.scheduled else 0.0
    age = -dt_h
    return decay_weight(age, half_life_for(ev, cfg)) * horizon_factor(age, h["lookback_h"], ev.structural)


# ------------------------------------------------------------------ assets, transmission, lenses
def asset_weights(assets: Sequence[Instrument], user_weights: dict[str, float] | None = None) -> dict[str, float]:
    """User weights if given (normalized), else liquidity-normalized. Always sums to 1."""
    if not assets:
        raise ValueError("no assets selected")
    raw = {a.id: (user_weights or {}).get(a.id, 0.0) if user_weights else a.liquidity_score for a in assets}
    tot = sum(raw.values())
    if tot <= 0:
        raise ValueError("asset weights sum to zero")
    return {k: v / tot for k, v in raw.items()}


def transmission(cfg: MapConfig, family: Family, channel, asset_class: str) -> float:
    fam = cfg.R.get(family.value, {})
    row = fam.get(channel.value) or fam.get("_") or {}
    return float(row.get(asset_class, 0.0))


def lens_allows(cfg: MapConfig, lens: Lens, ev: MacroEvent) -> bool:
    spec = cfg.lenses[lens.value]
    fams = spec["families"]
    if fams != "all" and ev.family.value not in fams:
        return False
    chans = spec.get("channels")
    return not chans or ev.channel.value in chans


def calibrate_kappa(raw_values: Iterable[float], target_median: float) -> float:
    """kappa such that the median positive raw maps to `target_median` impact (a 'typical busy day')."""
    pos = [r for r in raw_values if r > 0]
    if not pos:
        raise ValueError("no positive raw values to calibrate on")
    return math.atanh(target_median / 100.0) / statistics.median(pos)


def brightness(impact: float, gamma: float = 0.7) -> float:
    return (max(0.0, min(100.0, impact)) / 100.0) ** gamma


# ------------------------------------------------------------------ main scorer
def _adjacency(cfg: MapConfig) -> dict[str, list[tuple[str, str, float]]]:
    adj: dict[str, list[tuple[str, str, float]]] = defaultdict(list)
    for e in cfg.edges:
        adj[e["a"]].append((e["b"], e["type"], e["weight"]))
        adj[e["b"]].append((e["a"], e["type"], e["weight"]))
    return adj


def _primary(events, assets_v, instruments, cfg, now, horizon, lens, kappa, loc):
    """Per-country raw sums with per-event breakdown."""
    raw: dict[str, float] = defaultdict(float)
    signed: dict[str, float] = defaultdict(float)
    by_event: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    meta: dict[str, MacroEvent] = {}
    for ev in events:
        if not lens_allows(cfg, lens, ev):
            continue
        w = event_weight(ev, now, horizon, cfg)
        if w <= 0 or ev.magnitude <= 0:
            continue
        polarity = 0.0 if ev.t_event > now else ev.direction  # an unreleased outcome has no direction
        base = w * ev.magnitude * ev.confidence
        places = [(c, loc["primary"]) for c in ev.iso3_primary] + [(c, loc["affected"]) for c in ev.iso3_affected
                                                                   if c not in ev.iso3_primary]
        for a_id, v in assets_v.items():
            inst = instruments[a_id]
            r = transmission(cfg, ev.family, ev.channel, inst.asset_class)
            if r == 0.0:
                continue
            for g in inst.geo_exposure:
                for c, lf in places:
                    if g.iso3 != c:
                        continue
                    term = v * base * g.weight * lf
                    raw[c] += abs(r) * term
                    signed[c] += r * polarity * term
                    by_event[c][ev.id] += abs(r) * term
                    meta[ev.id] = ev
    return raw, signed, by_event, meta


def score_countries(
    events: Sequence[MacroEvent],
    assets: Sequence[Instrument],
    now: dt.datetime,
    horizon: Horizon,
    lens: Lens,
    cfg: MapConfig,
    covered: set[str],
    user_weights: dict[str, float] | None = None,
    kappa: float | None = None,
    countries: Iterable[str] | None = None,
) -> dict[str, CountryScore]:
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    kappa = cfg.coef["kappa"] if kappa is None else kappa
    loc = cfg.coef["loc_factor"]
    sp = cfg.coef["spillover"]
    lam, cap = sp["lambda"], sp["per_source_cap"]
    assets_v = asset_weights(assets, user_weights)
    instruments = {a.id: a for a in assets}
    raw, signed, by_event, meta = _primary(events, assets_v, instruments, cfg, now, horizon, lens, kappa, loc)

    universe_set = set(countries) if countries is not None else set(cfg.countries)
    universe = sorted(universe_set)
    P = {c: 100.0 * math.tanh(kappa * raw[c]) for c in universe if c in covered and raw.get(c, 0.0) > 0}
    dirP = {c: (signed[c] / raw[c]) for c in P}

    # ---- spillover from PRIMARY scores only: lambda per hop, 2 hops, per-source cap, typed edges
    adj = _adjacency(cfg)
    spill: dict[str, list[tuple[str, str, float, str]]] = defaultdict(list)  # target -> (source, edge_type, pts, label)
    for j, pj in P.items():
        items: dict[str, list[tuple[str, float]]] = defaultdict(list)  # target -> [(label, pts)]
        for k, t1, w1 in adj.get(j, ()):
            items[k].append((t1, lam * w1 * pj))
            if sp["hops"] >= 2:
                for c, t2, w2 in adj.get(k, ()):
                    if c != j and c != k:
                        items[c].append((f"{t1}>{t2}", lam * lam * w1 * w2 * pj))
        for c, lst in items.items():
            if c not in covered or c not in universe_set:
                continue
            total = sum(p for _, p in lst)
            scale = min(1.0, cap * pj / total) if total > 0 else 0.0  # per source->target cap
            for label, pts in lst:
                spill[c].append((j, label, pts * scale, label))

    out: dict[str, CountryScore] = {}
    for c in universe:
        if c not in covered:
            out[c] = CountryScore(c, horizon, 0.0, 0.0, {}, [], now, has_data=False)
            continue
        prim = P.get(c, 0.0)
        sp_pts = sum(p for _, _, p, _ in spill.get(c, ()))
        total = prim + sp_pts
        final = min(100.0, total)
        k = final / total if total > 0 else 0.0  # rescale points when the 100 clip binds so shares still sum to 1
        drivers: list[Driver] = []
        fam_pts: dict[Family, float] = {f: 0.0 for f in FAMILIES}
        if prim > 0:
            for eid, r_e in by_event[c].items():
                ev = meta[eid]
                pts = prim * r_e / raw[c] * k
                drivers.append(Driver("primary", ev.title, pts, 0.0, ev.family, ev.channel, ev.id))
                fam_pts[ev.family] += pts
        dir_num = prim * dirP.get(c, 0.0)
        merged: dict[tuple[str, str], float] = defaultdict(float)
        for j, et, pts, _ in spill.get(c, ()):
            merged[(j, et)] += pts
            dir_num += pts * dirP.get(j, 0.0)
        for (j, et), pts in merged.items():
            drivers.append(Driver("spillover", f"Spillover from {j} via {et}", pts * k, 0.0, None, None, None, et, j))
        denom = sum(d.points for d in drivers)
        drivers = [Driver(d.kind, d.title, d.points, d.points / denom if denom else 0.0, d.family, d.channel, d.event_id,
                          d.edge_type, d.source_iso3) for d in drivers]
        drivers.sort(key=lambda d: (-d.points, d.title))
        direction = max(-1.0, min(1.0, dir_num / total)) if total > 0 else 0.0
        out[c] = CountryScore(c, horizon, final, direction, fam_pts, drivers, now, True, prim * k, sp_pts * k)
    return out


# ------------------------------------------------------------------ determinism
def snapshot_id(events: Sequence[MacroEvent], assets_v: dict[str, float], now: dt.datetime, horizon: Horizon,
                lens: Lens, cfg: MapConfig, covered: set[str]) -> str:
    payload = {
        "cfg": cfg.version, "h": horizon.value, "l": lens.value, "now": now.astimezone(dt.UTC).isoformat(),
        "a": sorted((k, round(v, 9)) for k, v in assets_v.items()),
        "e": sorted((e.id, e.t_event.astimezone(dt.UTC).isoformat(), round(e.magnitude, 9), round(e.direction, 9),
                     round(e.confidence, 9), e.half_life_h) for e in events),
        "c": sorted(covered)}
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:16]
