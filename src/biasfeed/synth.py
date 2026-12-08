"""Deterministic SYNTHETIC world (seeded). Every record it produces is synthetic and must be labeled so.

Purpose: exercise the whole pipeline (features -> engine -> report -> grade -> calibrate) before real data
arrives. Returns carry a small, known dependence on the drivers (true betas = doctrine priors perturbed), so
the engine has a genuine but modest edge that the evaluation code must be able to recover.
"""
from __future__ import annotations

import bisect
import datetime as dt
import math
import random
from dataclasses import dataclass, field

from . import windows as W
from .cmecal import NY, SessionCalendar
from .engine import DriverInput, Regime, load_config
from .triage import Narrative, may_move_conviction, triage

INSTR = ("ES", "NQ", "RTY", "GC")
START_PX = {"ES": 5000.0, "NQ": 17500.0, "RTY": 2000.0, "GC": 2300.0}
VOL_BASE = {"ES": 16.0, "NQ": 20.0, "RTY": 21.0, "GC": 15.0}
VOL_INDEX = {"ES": "VIX", "NQ": "VXN", "RTY": "RVX", "GC": "GVZ"}
SHARE = {"overnight": 0.30, "gap": 0.05, "rth": 0.55, "evening": 0.10}
FRAG_KEYS = ("credit_growth", "leverage", "valuation", "complacency", "speculative_finance", "rates_too_low", "liquidity_mismatch")
QUADS = ("goldilocks", "reflation", "stagflation", "deflation_scare")
EVENT_KIND = {"CPI": "infl", "PCE": "infl", "NFP": "growth", "ISM": "growth", "FOMC": "policy"}
HIGH_IMPACT = {"CPI", "NFP", "FOMC", "PCE"}
LEVELS = {  # observable market levels derived from drivers (used as evidence numbers)
    "real_yield": ("ten year real yield", 2.0, 0.15, "percent"),
    "usd": ("dollar index", 103.0, 1.2, "points"),
    "credit_stress": ("high yield spread", 3.5, 0.4, "percent"),
    "policy_hawkish_repricing": ("two year yield", 4.0, 0.2, "percent"),
    "breakeven": ("ten year breakeven", 2.3, 0.08, "percent"),
    "term_premium": ("term premium", 0.5, 0.12, "percent"),
    "liquidity": ("reserve liquidity index", 100.0, 2.0, "points"),
    "revisions": ("earnings revision breadth", 50.0, 4.0, "percent"),
    "inflation_surprise": ("inflation surprise", 0.0, 1.0, "sigma"),
    "growth_surprise": ("growth surprise", 0.0, 1.0, "sigma"),
    "geopolitics_systemic": ("geopolitical risk index", 100.0, 10.0, "points"),
    "policy_gap": ("rule versus market policy gap", 0.0, 25.0, "basis points"),
    "fed_communication": ("Fed communication tone", 0.0, 1.0, "sigma"),
    "consumer_strength": ("consumer health composite", 0.0, 1.0, "sigma"),
    "research_signal": ("research synthesis signal", 0.0, 1.0, "sigma"),
    "washout": ("positioning washout score", 0.0, 1.0, "sigma"),
    "oil_risk_premium": ("oil risk premium", 0.0, 4.0, "dollars per barrel"),
    "equity_internals": ("equity internals composite", 0.0, 1.0, "sigma"),
    "seasonal_analog": ("seasonal analog signal", 0.0, 1.0, "sigma"),
    "inflation_pipeline": ("inflation pipeline signal", 0.0, 1.0, "sigma"),
}


@dataclass(frozen=True)
class Event:
    id: str
    name: str
    release_ts: dt.datetime
    importance: str
    consensus: float
    prior: float
    actual: float
    surprise_z: float


@dataclass
class DayState:
    d: dt.date
    z: dict
    shocks: dict  # infl / growth / policy -> z at release
    events: list
    regime: Regime
    vol: dict
    outage: bool
    headlines: list = field(default_factory=list)  # (Narrative, tag)
    frag: dict = field(default_factory=dict)  # stylized fragility features (0..3)


class SynthWorld:
    def __init__(self, start=dt.date(2023, 1, 2), end=dt.date(2025, 12, 31), seed: int = 7,
                 signal_strength: float = 0.7, cal: SessionCalendar | None = None, engine_cfg: dict | None = None):
        self.cal, self.seed, self.a = cal or SessionCalendar(), seed, signal_strength
        self.cfg = engine_cfg or load_config()
        self.drivers = list(self.cfg["drivers"])
        rng = random.Random(seed)
        self.days: list[dt.date] = []
        d = start
        while d <= end:
            if self.cal.is_open(d):
                self.days.append(d)
            d += dt.timedelta(days=1)
        self.pert = {i: {j: rng.uniform(-0.2, 0.2) for j in self.drivers} for i in INSTR}
        self._events = self._make_events(rng, start, end)
        self.state: dict[dt.date, DayState] = {}
        self._build_states(rng)
        self._segs = {i: ([], []) for i in INSTR}
        self.rets: dict[tuple[str, dt.date], dict] = {}
        self._build_prices(rng)

    # ---------- events ----------
    def _shift(self, d: dt.date) -> dt.date:
        while not self.cal.is_open(d):
            d += dt.timedelta(days=1)
        return d

    def _make_events(self, rng, start, end):
        out: dict[dt.date, list[Event]] = {}
        spec = {"CPI": (0.3, 0.1, dt.time(8, 30)), "NFP": (180.0, 60.0, dt.time(8, 30)),
                "PCE": (0.25, 0.08, dt.time(8, 30)), "ISM": (49.5, 1.5, dt.time(10, 0)),
                "FOMC": (0.0, 1.0, dt.time(14, 0))}
        y, m = start.year, start.month
        while dt.date(y, m, 1) <= end:
            first = dt.date(y, m, 1)
            plan = [("NFP", first + dt.timedelta(days=(4 - first.weekday()) % 7)),
                    ("ISM", first), ("CPI", dt.date(y, m, 12)), ("PCE", dt.date(y, m, 27))]
            if m in (1, 3, 5, 6, 7, 9, 11, 12):
                w = first + dt.timedelta(days=(2 - first.weekday()) % 7 + 14)
                plan.append(("FOMC", w))
            for name, day in plan:
                day = self._shift(day)
                if not (start <= day <= end):
                    continue
                cons, sd, tm = spec[name]
                z = max(-3.0, min(3.0, rng.gauss(0, 1)))
                ts = dt.datetime.combine(day, tm, tzinfo=NY)
                out.setdefault(day, []).append(Event(f"{name}-{day}", name, ts, "high" if name in HIGH_IMPACT else "medium",
                                                     cons, cons + rng.gauss(0, sd * 0.5), cons + z * sd, z))
            m, y = (1, y + 1) if m == 12 else (m + 1, y)
        return out

    def events_on(self, d: dt.date) -> list[Event]:
        return self._events.get(d, [])

    # ---------- states ----------
    def _build_states(self, rng):
        z = {j: 0.0 for j in self.drivers}
        quad, corr, clarity = "goldilocks", 1, 0.8
        phi = 0.9
        frag = {k: 1.0 for k in FRAG_KEYS}
        vol = dict(VOL_BASE)
        for d in self.days:
            if rng.random() > 0.97:
                quad = rng.choice(QUADS)
            if rng.random() < 0.02:
                corr = -corr
            clarity = max(0.5, min(1.0, clarity + rng.gauss(0, 0.03)))
            for j in self.drivers:
                z[j] = max(-3.0, min(3.0, phi * z[j] + math.sqrt(1 - phi * phi) * rng.gauss(0, 1)))
            evs = self.events_on(d)
            shocks = {"infl": 0.0, "growth": 0.0, "policy": 0.0}
            for e in evs:
                shocks[EVENT_KIND[e.name]] += e.surprise_z
            for i in INSTR:
                vol[i] = max(9.0, min(60.0, vol[i] + 0.1 * (VOL_BASE[i] - vol[i]) + rng.gauss(0, 0.6)))
            for k in FRAG_KEYS:
                frag[k] = max(0.0, min(3.0, frag[k] + 0.03 * (1.2 - frag[k]) + rng.gauss(0, 0.12)))
            heads = []
            if rng.random() < 0.25:
                n = Narrative("headline", rng.random() < 0.5, rng.random() < 0.4, rng.random() < 0.6, rng.random() < 0.7, rng.random() < 0.5)
                heads.append((n, triage(n)))
            ok = any(may_move_conviction(t, n) for n, t in heads)
            zz = dict(z)
            zz["geopolitics_systemic"] = (rng.uniform(1.0, 3.0) * rng.choice((1, 1, -1)) if ok else 0.0)
            self.state[d] = DayState(d, zz, shocks, list(evs), Regime(quad, corr, clarity), dict(vol),
                                     rng.random() < 0.03, heads, dict(frag))

    # ---------- betas / signal ----------
    def true_beta(self, inst: str, driver: str, regime: Regime) -> float:
        from .engine import _beta
        return _beta(self.cfg, inst, driver, regime) * (1 + self.pert[inst][driver])

    def _signal(self, inst, zmap, regime):
        return 0.8 * sum(self.true_beta(inst, j, regime) * v for j, v in zmap.items()) / 3.0

    # ---------- prices ----------
    def _build_prices(self, rng):
        px = dict(START_PX)
        for d in self.days:
            st = self.state[d]
            on, rth = W.overnight(self.cal, d), W.rth(self.cal, d)
            daily = W.daily(self.cal, d)
            tb = [on.start, on.end, rth.start, rth.end, daily.end]
            hours = [(tb[k + 1] - tb[k]).total_seconds() / 3600 for k in range(4)]
            f = [rng.gauss(0, 1) for _ in range(4)]
            ev_mult = 1.25 if st.events else 1.0
            fomc = any(e.name == "FOMC" for e in st.events)
            for i in INSTR:
                sd = st.vol[i] / 100 / math.sqrt(252) * math.exp(rng.gauss(0, 0.1))
                zm = {j: v for j, v in st.z.items() if j not in ("inflation_surprise", "growth_surprise")}
                zm["inflation_surprise"], zm["growth_surprise"] = 0.3 * st.z["inflation_surprise"], 0.3 * st.z["growth_surprise"]
                sig_p = self._signal(i, zm, st.regime)
                shock_sig = 0.8 * (self.true_beta(i, "inflation_surprise", st.regime) * st.shocks["infl"]
                                   + self.true_beta(i, "growth_surprise", st.regime) * st.shocks["growth"]
                                   + self.true_beta(i, "policy_hawkish_repricing", st.regime) * st.shocks["policy"] * (0.0 if fomc else 1.0)) / 3.0
                sig = [sig_p, 0.6 * shock_sig, 0.5 * sig_p + 0.4 * shock_sig, 0.2 * sig_p]
                rho = 0.0 if i == "GC" else 0.6
                lvl, rets = px[i], []
                shares = [SHARE["overnight"], SHARE["gap"], SHARE["rth"], SHARE["evening"]]
                sigmas = []
                for k in range(4):
                    mult = (ev_mult if k in (1, 2) else 1.0) * (1.3 if fomc and k == 2 else 1.0)
                    s_k = sd * math.sqrt(shares[k]) * mult
                    noise = rho * f[k] + math.sqrt(1 - rho * rho) * rng.gauss(0, 1)
                    rets.append(s_k * (self.a * sig[k] + noise))
                    sigmas.append(s_k)
                for k in range(4):
                    p0 = lvl
                    p1 = p0 * math.exp(rets[k])
                    n = max(2, int(hours[k] * 2))
                    wv = [0.0]
                    for _ in range(n):
                        wv.append(wv[-1] + rng.gauss(0, 1) * math.sqrt(1 / n))
                    br = [wv[m] - (m / n) * wv[-1] for m in range(n + 1)]
                    seg = [p0 * math.exp(math.log(p1 / p0) * m / n + sigmas[k] * br[m]) for m in range(n + 1)]
                    seg[0], seg[-1] = p0, p1
                    starts, segs = self._segs[i]
                    starts.append(tb[k].timestamp())
                    segs.append((tb[k].timestamp(), tb[k + 1].timestamp(), seg))
                    lvl = p1
                px[i] = lvl
                self.rets[(i, d)] = {"overnight": rets[0], "gap": rets[1], "rth": rets[2], "evening": rets[3]}

    def price_at(self, inst: str, t: dt.datetime) -> float:
        starts, segs = self._segs[inst]
        ts = t.timestamp()
        k = bisect.bisect_right(starts, ts) - 1
        if k < 0:
            return segs[0][2][0]
        t0, t1, pts = segs[k]
        if ts >= t1:
            return pts[-1]
        x = (ts - t0) / (t1 - t0) * (len(pts) - 1)
        m = int(x)
        return pts[m] + (pts[min(m + 1, len(pts) - 1)] - pts[m]) * (x - m)

    def window_prices(self, inst: str, w: W.Window) -> tuple[float, float, list[float]]:
        starts, segs = self._segs[inst]
        a, b = w.start.timestamp(), w.end.timestamp()
        path = []
        for t0, t1, pts in segs[bisect.bisect_left(starts, a - 1) : bisect.bisect_right(starts, b)]:
            for m, p in enumerate(pts):
                t = t0 + (t1 - t0) * m / (len(pts) - 1)
                if a < t <= b:
                    path.append(p)
        return self.price_at(inst, w.start), self.price_at(inst, w.end), path

    def vol_level(self, inst: str, d: dt.date) -> float:
        return self.state[d].vol[inst]

    def variance_share(self, w: W.Window) -> float:
        if w.horizon == "overnight":
            return SHARE["overnight"]
        if w.horizon == "rth":
            span = (w.end - w.start).total_seconds() / 3600
            return SHARE["rth"] * span / 6.5
        if w.horizon == "daily":
            return 1.0
        return 5.0

    # ---------- point-in-time feature access ----------
    def regime_at(self, d: dt.date) -> Regime:
        return self.state[d].regime

    def market_levels(self, d: dt.date, zmap: dict) -> dict:
        return {j: round(LEVELS[j][1] + LEVELS[j][2] * zmap.get(j, 0.0), 2) for j in LEVELS}

    def drivers_for(self, horizon: str, d: dt.date, cutoff: dt.datetime, *, with_shocks: bool, rng_key: int = 0):
        """Drivers known at `cutoff` for trade date d (persistent state observed the prior evening; shocks at 08:30)."""
        st = self.state[d]
        rr = random.Random(f"{self.seed}-{d}-{horizon}-{rng_key}")
        out, zmap = [], dict(st.z)
        for j, v in st.z.items():
            if j in ("inflation_surprise", "growth_surprise") and with_shocks:
                continue
            age = rr.uniform(0.5, 10.0) if horizon in ("overnight", "daily") else rr.uniform(10.0, 16.0) if horizon == "rth" else rr.uniform(6.0, 30.0)
            if j in ("inflation_surprise", "growth_surprise"):
                v = 0.3 * v
            out.append(DriverInput(j, v, cutoff - dt.timedelta(hours=age)))
        if with_shocks:
            for j, key in (("inflation_surprise", "infl"), ("growth_surprise", "growth")):
                z0 = 0.3 * st.z[j]
                zz = max(-3.0, min(3.0, z0 + st.shocks[key]))
                rel = [e for e in st.events if EVENT_KIND[e.name] == key and e.release_ts <= cutoff]
                out.append(DriverInput(j, zz, rel[0].release_ts if rel else cutoff - dt.timedelta(hours=12)))
                zmap[j] = zz
        return tuple(out), zmap
