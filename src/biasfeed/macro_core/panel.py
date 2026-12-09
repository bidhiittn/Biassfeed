"""Country Analysis Panel: structured sections plus a grounded template narrative and its validator.

The narrative is deterministic template text; an LLM may later rephrase it, but any text (template or
LLM) must pass `validate_narrative`: no advice language, no number absent from the panel, no dangling
citation. Scores are impact salience, never predictions.
"""
from __future__ import annotations

import datetime as dt
import math
import re
from collections.abc import Callable, Sequence

from . import engine as E
from .config import MapConfig
from .regime import classify
from .types import CountryScore, Family, Horizon, Instrument, Lens, MacroEvent

BANNED = re.compile(r"\b(buy|sell|short(?:ing)?|recommend\w*|you should|price target|guarantee\w*|will (?:rally|crash|soar|plunge)|"
                    r"strong buy|go long|take profit|stop[- ]loss)\b", re.I)
READS = {"geopolitical": Family.GEOPOLITICAL, "geoeconomic": Family.GEOECONOMIC, "cyber": Family.CYBER}


class _Nums:
    """Registers every number that appears in narrative text so the validator can check it."""

    def __init__(self):
        self.vals: list[str] = []

    def __call__(self, x: float, nd: int = 0) -> str:
        s = f"{x:.{nd}f}"
        self.vals.append(s)
        return s


def direction_label(d: float) -> str:
    return "mixed" if abs(d) < 0.15 else "tailwind" if d > 0 else "headwind"


def _strength(points: float, primary: float) -> str:
    r = points / primary if primary else 0.0
    return "High" if r >= 0.25 else "Medium" if r >= 0.1 else "Low"


def _asset_rows(iso3, events, assets, assets_v, cfg, now, horizon, lens, kappa, nums) -> list[dict]:
    rows = []
    instruments = {a.id: a for a in assets}
    for a in assets:
        raw, signed, _, _ = E._primary(events, {a.id: 1.0}, instruments, cfg, now, horizon, lens, kappa, cfg.coef["loc_factor"])
        g = next((x for x in a.geo_exposure if x.iso3 == iso3), None)
        if g is None:
            continue
        r = raw.get(iso3, 0.0)
        mag = 100.0 * math.tanh(kappa * r)
        rows.append({"id": a.id, "ticker": a.ticker, "name": a.name, "exposure": round(g.weight, 4),
                     "direction": direction_label(signed.get(iso3, 0.0) / r) if r else "mixed", "magnitude": round(mag, 1),
                     "primary_channel": g.primary_channel.value,
                     "rationale": f"{nums(100 * g.weight)}% of the modeled exposure sits in this country, via {g.basis}"})
    rows.sort(key=lambda x: -x["magnitude"])
    return rows


def build_panel(iso3: str, scores: dict[str, CountryScore], events: Sequence[MacroEvent], cfg: MapConfig,
                assets: Sequence[Instrument], now: dt.datetime, horizon: Horizon, lens: Lens,
                macro_fn: Callable[[str], dict | None], covered: set[str], snapshot_id: str,
                user_weights: dict[str, float] | None = None, kappa: float | None = None) -> dict:
    kappa = cfg.coef["kappa"] if kappa is None else kappa
    name = cfg.countries.get(iso3, {}).get("name", iso3)
    sc = scores.get(iso3)
    nums = _Nums()
    head = {"iso3": iso3, "name": name, "horizon": horizon.value, "lens": lens.value, "as_of": now.astimezone(dt.UTC).isoformat(),
            "snapshot_id": snapshot_id}
    if sc is None or not sc.has_data:
        return {"header": {**head, "impact": None, "direction": None, "has_data": False}, "status": "no data",
                "narrative": {"text": f"No data coverage for {name} in the current dataset.", "citations": []},
                "sources": [], "numbers": [], "synthetic": False}
    assets_v = E.asset_weights(assets, user_weights)
    by_id = {e.id: e for e in events}
    drivers = sc.drivers[:8]
    srcs: list = []
    idx: dict[str, int] = {}

    def cite(ev: MacroEvent) -> list[int]:
        out = []
        for s in ev.sources:
            if s.url not in idx:
                srcs.append(s)
                idx[s.url] = len(srcs)
            out.append(idx[s.url])
        return out

    top = []
    for i, d in enumerate(drivers, 1):
        ev = by_id.get(d.event_id) if d.event_id else None
        top.append({"rank": i, "kind": d.kind, "title": d.title, "points": round(d.points, 2), "share": round(d.share, 4),
                    "family": d.family.value if d.family else None, "edge_type": d.edge_type, "source_iso3": d.source_iso3,
                    "citations": cite(ev) if ev else []})
    macro = macro_fn(iso3)
    regime = classify(macro["axes"], cfg) if macro else None
    # outgoing spillovers: other countries whose score contains a driver sourced here
    out_sp: dict[tuple[str, str], float] = {}
    for c, s in scores.items():
        for d in s.drivers:
            if d.kind == "spillover" and d.source_iso3 == iso3:
                out_sp[(c, d.edge_type or "")] = out_sp.get((c, d.edge_type or ""), 0.0) + d.points
    spill = [{"iso3": c, "name": cfg.countries.get(c, {}).get("name", c), "edge_type": et, "points": round(p, 2),
              "strength": _strength(p, sc.primary_impact)} for (c, et), p in sorted(out_sp.items(), key=lambda kv: -kv[1])[:8]]
    rel = lambda e: iso3 in e.iso3_primary or iso3 in e.iso3_affected  # noqa: E731
    cal = [e for e in sorted(events, key=lambda e: e.t_event) if e.scheduled and e.t_event > now and rel(e)][:5]
    calendar = [{"title": e.title, "t_event": e.t_event.astimezone(dt.UTC).isoformat(), "family": e.family.value,
                 "consensus": None, "citations": cite(e)} for e in cal]
    reads = {}
    for key, fam in READS.items():
        evs = [e for e in events if e.family == fam and rel(e) and e.t_event <= now + dt.timedelta(hours=120)]
        evs.sort(key=lambda e: -e.magnitude)
        reads[key] = ({"count": len(evs), "top": [{"title": e.title, "magnitude": e.magnitude, "citations": cite(e)} for e in evs[:3]]}
                      if evs else {"status": "no data"})
    scenarios = [{"trigger": f"If {e.title} surprises to the adverse side", "channel": e.channel.value,
                  "transmission": f"{e.channel.value} channel into the selected assets most exposed to {name}",
                  "when": e.t_event.astimezone(dt.UTC).isoformat(), "kind": "conditional analysis, not a prediction"} for e in cal[:3]]
    assets_rows = _asset_rows(iso3, events, assets, assets_v, cfg, now, horizon, lens, kappa, nums)

    fresh_h = min(((now - dt.datetime.fromisoformat(s.retrieved_at_utc)).total_seconds() / 3600 for s in srcs), default=None)
    agree = abs(sc.direction)
    conf = (min(len(srcs) / 5, 1) + (0.0 if fresh_h is None else 1.0 if fresh_h <= 24 else 0.5 if fresh_h <= 72 else 0.2) + agree) / 3
    synthetic = any(e.synthetic for e in events) or bool(macro and macro.get("synthetic"))  # spillover-only panels inherit the dataset label
    badge = "low" if synthetic or conf < 0.4 else "medium" if conf < 0.7 else "high"

    # ---- grounded narrative (template); every number goes through `nums`
    sents = []
    first_c = top[0]["citations"] if top and top[0]["citations"] else []
    ref = lambda c: "".join(f"[{n}]" for n in c)  # noqa: E731
    dl_phrase = lambda d: "a mixed effect" if direction_label(d) == "mixed" else f"a net {direction_label(d)}"  # noqa: E731
    sents.append(f"{name} carries an impact salience of {nums(sc.impact)} out of {nums(100)} under the {lens.value} lens for the {horizon.value} "
                 f"horizon, {dl_phrase(sc.direction)} for the selected assets.")
    if top:
        t = top[0]
        sents.append(f"The largest driver is {t['title']}, at {nums(100 * t['share'])}% of the score {ref(first_c)}.".replace(" .", "."))
    if sc.spillover_impact > 0:
        sents.append(f"About {nums(sc.spillover_impact)} of the score points arrive through spillover edges rather than local events.")
    if regime and regime["name"] != "Insufficient data":
        sents.append(f"The country regime read is {regime['name']}.")
    if calendar:
        sents.append(f"{nums(len(calendar))} scheduled {'event is' if len(calendar) == 1 else 'events are'} relevant in the coming window {ref(calendar[0]['citations'])}.".replace(" .", "."))
    if synthetic:
        sents.append("All inputs shown here are synthetic and labeled as such.")
    sents.append("This is impact salience for the selected assets, not a price forecast.")
    text = " ".join(sents)
    panel = {
        "header": {**head, "impact": round(sc.impact, 2), "direction": round(sc.direction, 3), "direction_label": direction_label(sc.direction),
                   "has_data": True, "primary_impact": round(sc.primary_impact, 2), "spillover_impact": round(sc.spillover_impact, 2)},
        "macro_snapshot": macro or {"status": "no data"}, "regime_read": regime or {"status": "no data"},
        "geopolitical_read": reads["geopolitical"], "geoeconomic_read": reads["geoeconomic"], "cyber_read": reads["cyber"],
        "impact_on_assets": assets_rows, "spillovers": spill, "calendar": calendar, "top_drivers": top, "scenarios": scenarios,
        "sources": [vars(s) for s in srcs], "confidence": {"badge": badge, "n_sources": len(srcs), "freshness_h": None if fresh_h is None else round(fresh_h, 1),
                                                           "agreement": round(agree, 3), "synthetic": synthetic},
        "narrative": {"text": text, "citations": sorted({n for n in re.findall(r"\[(\d+)\]", text) for n in [int(n)]})},
        "numbers": nums.vals, "synthetic": synthetic,
        "family_contrib": {k.value: round(v, 2) for k, v in sc.family_contrib.items() if v},
    }
    return panel


def validate_narrative(text: str, panel: dict) -> list[str]:
    """Failure codes; empty list = grounded. Checks advice language, ungrounded numbers, dangling citations."""
    fails = []
    if BANNED.search(text):
        fails.append("advice_language")
    n_src = len(panel.get("sources", []))
    cites = [int(c) for c in re.findall(r"\[(\d+)\]", text)]
    if any(c < 1 or c > n_src for c in cites):
        fails.append("dangling_citation")
    bare = re.sub(r"\[\d+\]", "", text)
    allowed = set(panel.get("numbers", []))
    for tok in re.findall(r"(?<![\w.])-?\d+(?:\.\d+)?", bare):
        if tok not in allowed and tok.lstrip("-") not in allowed:
            fails.append(f"ungrounded_number:{tok}")
    return fails
