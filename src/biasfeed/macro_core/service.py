"""Map service: selection rules, scoring snapshots, country panels, notices, regime. Backs /v1/map/*."""
from __future__ import annotations

import datetime as dt
from collections import OrderedDict
from collections.abc import Callable

from . import engine as E
from .config import MapConfig, load_map_config
from .panel import build_panel
from .regime import AXES, classify
from .store import MapStore
from .synth_map import COUNTRIES, COVERED, build_events, macro_snapshot
from .types import Horizon, Instrument, Lens, Market

NOTICE_CATEGORY = {"Geopolitical": "Geopolitics", "Geoeconomic": "Geoeconomics", "Cyber": "Cyber", "Monetary": "CB",
                   "EconData": "Data", "RatesCredit": "Data", "Fundamental": "Data"}
THEME_NAMES = {"A": "Network Glow", "B": "Amber Flows", "C": "Dense Lilac"}


class MapService:
    def __init__(self, cfg: MapConfig | None = None, store: MapStore | None = None, events=None,
                 now_fn: Callable[[], dt.datetime] | None = None, macro_fn=macro_snapshot, covered=COVERED, live=None):
        self.cfg = cfg or load_map_config()
        self.store = store or MapStore()
        self.now_fn = now_fn or (lambda: dt.datetime.now(dt.UTC))
        self.macro_fn, self.covered, self.live = macro_fn, set(covered), live
        self.store.put_events(events if events is not None else build_events(self.now_fn()))
        self._cache: OrderedDict[str, dict] = OrderedDict()

    # ---------- selection (explicit tickers > top-25 liquid in chosen markets > default basket, flagged)
    def resolve_selection(self, markets: list[str] | None = None, tickers: list[str] | None = None) -> dict:
        uni = self.cfg.universe
        mk = {Market(m) for m in (markets or []) if m in {x.value for x in Market}}
        if tickers:
            want = {t.strip().upper() for t in tickers if t.strip()}
            picked = [i for i in uni.values() if i.id.upper() in want or i.ticker.upper() in want]  # explicit picks override the market filter
            found = {i.ticker.upper() for i in picked} | {i.id.upper() for i in picked}
            if picked:
                return {"assets": sorted(picked, key=lambda i: i.id), "mode": "explicit", "default_basket": False,
                        "unresolved": sorted(want - found)}
        if mk:
            pool = sorted((i for i in uni.values() if i.market in mk), key=lambda i: (-i.liquidity_score, i.id))
            n = self.cfg.coef["top_n_liquid"]
            return {"assets": pool[:n], "mode": "top_liquid", "default_basket": False, "unresolved": []}
        return {"assets": [uni[i] for i in self.cfg.basket], "mode": "default_basket", "default_basket": True,
                "unresolved": sorted({t.strip().upper() for t in (tickers or [])})}

    def _window_events(self, now: dt.datetime):
        return self.store.events(now - dt.timedelta(days=14), now + dt.timedelta(days=7))

    def _compute(self, markets, tickers, horizon: Horizon, lens: Lens, asof: dt.datetime | None):
        now = asof or self.now_fn()
        sel = self.resolve_selection(markets, tickers)
        events = self._window_events(now)
        scores = E.score_countries(events, sel["assets"], now, horizon, lens, self.cfg, self.covered)
        av = E.asset_weights(sel["assets"])
        sid = E.snapshot_id(events, av, now, horizon, lens, self.cfg, self.covered)
        axes = {a: None for a in AXES}
        snaps = [s["axes"] for c in COUNTRIES if (s := self.macro_fn(c))]
        if snaps:
            axes = {a: round(sum(s[a] for s in snaps) / len(snaps), 3) for a in AXES}
        regime = classify(axes, self.cfg)
        meta = {"asset_ids": [a.id for a in sel["assets"]], "mode": sel["mode"], "default_basket": sel["default_basket"],
                "n_events": len(events), "cfg": self.cfg.version, "synthetic": True}
        self.store.put_snapshot(sid, now, horizon, lens.value, meta, scores, regime)
        out = {"sel": sel, "now": now, "events": events, "scores": scores, "sid": sid, "regime": regime, "axes": axes}
        self._cache[sid] = out
        while len(self._cache) > 16:
            self._cache.popitem(last=False)
        return out

    # ---------- API payloads
    def scores(self, markets=None, tickers=None, horizon="Daily", lens="AllMacro", asof=None) -> dict:
        h, l = Horizon(horizon), Lens(lens)
        r = self._compute(markets, tickers, h, l, asof)
        sc = {c: [round(s.impact, 2), round(s.direction, 3)] for c, s in r["scores"].items() if s.has_data and s.impact > 0}
        return {"snapshot_id": r["sid"], "as_of": r["now"].isoformat(), "horizon": horizon, "lens": lens,
                "theme": self.cfg.lenses[lens]["default_theme"], "gamma": self.cfg.coef["gamma"],
                "selection": {"mode": r["sel"]["mode"], "default_basket": r["sel"]["default_basket"],
                              "chip": "Showing default liquid-majors basket" if r["sel"]["default_basket"] else None,
                              "assets": [a.id for a in r["sel"]["assets"]], "unresolved": r["sel"]["unresolved"]},
                "covered": sorted(self.covered), "scores": sc, "regime": r["regime"], "synthetic": True,
                "label": "[SYNTHETIC] impact salience on synthetic events; not a price forecast"}

    def country(self, iso3: str, markets=None, tickers=None, horizon="Daily", lens="AllMacro", asof=None) -> dict:
        iso3 = iso3.upper()
        if iso3 not in self.cfg.countries:
            raise KeyError(iso3)
        h, l = Horizon(horizon), Lens(lens)
        r = self._compute(markets, tickers, h, l, asof)
        panel = build_panel(iso3, r["scores"], r["events"], self.cfg, r["sel"]["assets"], r["now"], h, l, self.macro_fn,
                            self.covered, r["sid"])
        lm = self._live_macro(iso3)
        if lm:
            panel["live_macro"] = lm
        return panel

    LIVE_US = ("DGS2", "DGS10", "T10YIE", "BAMLH0A0HYM2", "BLS_UNRATE", "BLS_CPI_U_ALL", "BEA_GDP_REAL_QOQ_SAAR", "EIA_WTI_SPOT")

    def _live_macro(self, iso3: str) -> dict | None:
        """Real public-source values (not synthetic) for the US panel when the live refresher has data."""
        if iso3 != "USA" or self.live is None:
            return None
        from ..live import LABELS
        rows = [{"id": s, "label": LABELS.get(s, s), "obs_date": v[0], "value": v[1]} for s in self.LIVE_US if (v := self.live.latest(s))]
        return {"live": True, "source": "public APIs (FRED, BLS, BEA, EIA)", "series": rows} if rows else None

    def notices(self, category: str | None = None, min_severity: int = 1, limit: int = 50) -> dict:
        now = self.now_fn()
        rows = []
        for e in self.store.events(now - dt.timedelta(days=7), now + dt.timedelta(days=7)):
            sev = 1 + min(4, int(e.magnitude * 5))
            cat = NOTICE_CATEGORY[e.family.value]
            if sev < min_severity or (category and cat != category):
                continue
            rows.append({"id": e.id, "title": e.title, "category": cat, "severity": sev, "iso3": list(e.iso3_primary + e.iso3_affected),
                         "t_event": e.t_event.isoformat(), "scheduled": e.scheduled, "sources": len(e.sources), "synthetic": e.synthetic})
        rows.sort(key=lambda r: (-r["severity"], r["t_event"]))
        return {"notices": rows[:limit], "banner": any(r["severity"] >= 4 for r in rows), "total": len(rows)}

    def regime(self) -> dict:
        r = self._compute(None, None, Horizon.DAILY, Lens.ALL_MACRO, None)
        return {"global": r["regime"], "axes": r["axes"], "synthetic": True}

    def bootstrap(self) -> dict:
        uni = self.cfg.universe
        rank = {i.id: n for n, i in enumerate(sorted(uni.values(), key=lambda i: -i.liquidity_score), 1)}
        return {
            "instruments": [{"id": i.id, "ticker": i.ticker, "name": i.name, "market": i.market.value, "liquidity": i.liquidity_score,
                             "rank": rank[i.id], "tags": list(i.tags), "limited_mapping": False} for i in uni.values()],
            "markets": [{"id": m.value, "label": {"stock": "Stocks", "etf": "ETFs / Funds", "future": "Futures"}[m.value]} for m in Market],
            "lenses": [{"id": k, "default_theme": v["default_theme"]} for k, v in self.cfg.lenses.items()],
            "horizons": list(self.cfg.horizons), "themes": THEME_NAMES, "default_basket": [uni[i].ticker for i in self.cfg.basket],
            "countries": [{"iso3": c["iso3"], "name": c["name"], "kind": c["kind"]} for c in self.cfg.countries.values()],
            "covered": sorted(self.covered), "gamma": self.cfg.coef["gamma"], "synthetic": True,
            "notice": "[SYNTHETIC] all map data is synthetic and labeled; countries outside coverage show 'no data'."}

    @staticmethod
    def instruments_of(ids: list[str], cfg: MapConfig) -> list[Instrument]:
        return [cfg.universe[i] for i in ids]
