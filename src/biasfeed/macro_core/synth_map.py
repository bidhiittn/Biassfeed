"""Deterministic SYNTHETIC macro world for the map. Every title starts with "[SYNTHETIC]"; every source is
`synthetic://`. None of it is real data and it must never be presented as such. Countries outside
COVERED have no snapshot and show "no data"."""
from __future__ import annotations

import datetime as dt
import random

from .types import Channel, Family, MacroEvent, SourceRef

COUNTRIES = ("USA", "CHN", "JPN", "DEU", "GBR", "FRA", "ITA", "CAN", "AUS", "KOR", "IND", "BRA", "MEX", "RUS", "SAU", "TUR",
             "CHE", "ESP", "NLD", "TWN", "IDN", "ZAF", "ARE", "SGP")
CHOKEPOINTS = ("XHRM", "XSUZ", "XMAL", "XPAN", "XBAB", "XBOS", "XTWN", "XCGH")
COVERED = frozenset(COUNTRIES) | frozenset(CHOKEPOINTS)
TAG = "[SYNTHETIC] "

# family -> [(title, channel, subfamily, polarity_sign_pool, place pool)]
_T = {
    Family.MONETARY: [("central bank decision vs OIS-implied", Channel.RATES, "cb_decision"), ("policy guidance shift", Channel.RATES, None),
                      ("balance-sheet change", Channel.LIQUIDITY, None), ("FX intervention", Channel.FX, None)],
    Family.RATES_CREDIT: [("sovereign auction tail", Channel.RATES, None), ("credit spread widening", Channel.RISK_SENTIMENT, None),
                          ("funding-market stress reading", Channel.LIQUIDITY, None)],
    Family.ECON_DATA: [("CPI surprise", Channel.RATES, "scheduled_data"), ("payrolls surprise", Channel.RATES, "scheduled_data"),
                       ("PMI surprise", Channel.EARNINGS, "scheduled_data"), ("retail sales surprise", Channel.EARNINGS, "scheduled_data")],
    Family.FUNDAMENTAL: [("crude inventory draw", Channel.COMMODITY, None), ("output-policy decision", Channel.COMMODITY, None),
                         ("earnings-revision breadth shift", Channel.EARNINGS, None)],
    Family.CYBER: [("critical-infrastructure outage", Channel.SUPPLY_CHAIN, "cyber_ongoing"), ("financial-sector intrusion", Channel.RISK_SENTIMENT, None)],
    Family.GEOPOLITICAL: [("regional escalation", Channel.RISK_SENTIMENT, None), ("shipping-lane disruption", Channel.COMMODITY, None),
                          ("energy-infrastructure incident", Channel.COMMODITY, None)],
    Family.GEOECONOMIC: [("tariff announcement", Channel.SUPPLY_CHAIN, "tariff"), ("sanctions package", Channel.SANCTIONS, "sanctions"),
                         ("export-control update", Channel.SUPPLY_CHAIN, None)],
}
_W = {Family.MONETARY: 22, Family.RATES_CREDIT: 18, Family.ECON_DATA: 34, Family.FUNDAMENTAL: 20, Family.CYBER: 14,
      Family.GEOPOLITICAL: 22, Family.GEOECONOMIC: 16}  # sums to 146


def build_events(now: dt.datetime, seed: int = 7) -> list[MacroEvent]:
    rng = random.Random(seed)
    out: list[MacroEvent] = []
    n = 0
    for fam, count in _W.items():
        for _ in range(count):
            title, ch, sub = rng.choice(_T[fam])
            primary = tuple(rng.sample(COUNTRIES, 1))
            if fam is Family.GEOPOLITICAL and ch is Channel.COMMODITY and rng.random() < 0.6:
                primary = (rng.choice(CHOKEPOINTS),) + primary
            affected = tuple(c for c in rng.sample(COUNTRIES, 2) if c not in primary)
            future = fam is Family.ECON_DATA and rng.random() < 0.45 or (fam is Family.MONETARY and rng.random() < 0.3)
            age_h = -rng.uniform(1, 120) if future else rng.uniform(0.5, 96)
            n += 1
            eid = f"syn{n:03d}"
            out.append(MacroEvent(
                id=eid, family=fam, title=f"{TAG}{primary[-1]} {title}", iso3_primary=primary, iso3_affected=affected,
                t_event=now - dt.timedelta(hours=age_h), magnitude=round(0.12 + 0.83 * rng.random() ** 2, 3),
                direction=0.0 if future else rng.choice((-1.0, -0.5, 0.5, 1.0)), confidence=round(rng.uniform(0.6, 1.0), 2),
                channel=ch, subfamily=sub, scheduled=future or fam is Family.ECON_DATA,
                structural=sub in ("sanctions", "tariff"), synthetic=True,
                sources=(SourceRef("[SYNTHETIC] BiasFeed generator", f"synthetic://biasfeed/map/{eid}", now.astimezone(dt.UTC).isoformat(),
                                   "synthetic"),)))
    assert len(out) == 146
    return out


def macro_snapshot(iso3: str, seed: int = 7) -> dict | None:
    """Synthetic indicators for covered countries; None (= 'no data') elsewhere."""
    if iso3 not in COUNTRIES:
        return None
    r = random.Random(f"{seed}:{iso3}")
    z = {a: round(r.uniform(-1.6, 1.6), 2) for a in ("growth", "inflation", "policy", "liquidity", "credit", "geopolitics")}
    return {"synthetic": True, "label": "[SYNTHETIC] illustrative values, not measured data", "axes": z,
            "gdp_growth_pct": round(2.0 + z["growth"], 1), "cpi_yoy_pct": round(3.0 + z["inflation"], 1),
            "policy_rate_pct": round(3.5 + z["policy"], 2), "ten_year_pct": round(3.8 + 0.6 * z["policy"], 2)}
