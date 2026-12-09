"""Live data refresher: pulls keyed + keyless public sources into the observation store on start and hourly.

Keys come ONLY from environment variables (Codespaces secrets): FRED_API_KEY, BLS_API_KEY, BEA_API_KEY, EIA_API_KEY.
A source with no key is skipped and reported as such. Failures are logged per source and never crash the app;
the UI shows exactly which sources are live, stale or failing. Nothing here is fabricated: no data = no row.
"""
from __future__ import annotations

import datetime as dt
import os
import threading
from collections.abc import Callable, Mapping

from .connectors.base import Http, UrllibHttp
from .connectors.macro import BeaConnector, BlsConnector, EiaConnector
from .connectors.sources import FredConnector, NYFedSofrConnector, TreasuryConnector
from .ingest import Ingestor

FRED_SERIES = {"DGS2": "US 2y Treasury yield (%)", "DGS10": "US 10y Treasury yield (%)", "DFII10": "US 10y real yield (%)",
               "T10YIE": "10y breakeven inflation (%)", "BAMLH0A0HYM2": "High-yield spread (%)", "DTWEXBGS": "Broad USD index",
               "THREEFYTP10": "10y term premium (%)", "VIXCLS": "VIX", "CPIAUCSL": "CPI (FRED, index)", "UNRATE": "Unemployment (FRED, %)",
               "DCOILWTICO": "WTI crude (FRED, $/bbl)"}
LABELS = {**FRED_SERIES, "SOFR": "SOFR (%)", "UST_PAR_2YR": "Treasury par 2y (%)", "UST_PAR_10YR": "Treasury par 10y (%)",
          "UST_PAR_30YR": "Treasury par 30y (%)", "UST_REAL_10YR": "Treasury real 10y (%)", "BLS_CPI_U_ALL": "CPI-U all items (index)",
          "BLS_UNRATE": "Unemployment rate (%)", "BLS_NFP_TOTAL": "Nonfarm payrolls (thousands)", "BEA_GDP_REAL_QOQ_SAAR": "Real GDP, q/q SAAR (%)",
          "EIA_WTI_SPOT": "WTI spot ($/bbl)", "EIA_BRENT_SPOT": "Brent spot ($/bbl)"}
KEYS = {"fred": "FRED_API_KEY", "bls": "BLS_API_KEY", "bea": "BEA_API_KEY", "eia": "EIA_API_KEY"}


class LiveRefresher:
    def __init__(self, db, http: Http | None = None, env: Mapping[str, str] | None = None,
                 now: Callable[[], dt.datetime] | None = None):
        self.db, self.http = db, http or UrllibHttp()
        self.env = os.environ if env is None else env
        self.now = now or (lambda: dt.datetime.now(dt.UTC))
        self.ing = Ingestor(db)
        self.status: dict[str, dict] = {}
        self._t: threading.Thread | None = None
        self._stop = threading.Event()

    def key(self, source: str) -> str | None:
        return (self.env.get(KEYS[source]) or "").strip() or None

    def jobs(self) -> list[tuple[str, Callable]]:
        y, today = self.now().year, self.now().date()
        since = today - dt.timedelta(days=400)
        j: list[tuple[str, Callable]] = [("treasury_par", lambda: TreasuryConnector(self.http).fetch(y, "par")),
                                         ("treasury_real", lambda: TreasuryConnector(self.http).fetch(y, "real")),
                                         ("nyfed_sofr", lambda: NYFedSofrConnector(self.http).fetch(30))]
        if (k := self.key("fred")):
            fc = FredConnector(self.http, k)
            j += [(f"fred:{sid}", (lambda s=sid: fc.fetch(s, since))) for sid in FRED_SERIES]
        if (k := self.key("bls")):
            j.append(("bls", lambda key=k: BlsConnector(self.http, key).fetch()))
        if (k := self.key("bea")):
            j.append(("bea", lambda key=k: BeaConnector(self.http, key).fetch()))
        if (k := self.key("eia")):
            j.append(("eia", lambda key=k: EiaConnector(self.http, key).fetch()))
        return j

    def refresh_once(self) -> dict[str, dict]:
        for name, fetch in self.jobs():
            src = name.split(":")[0]
            n = self.ing.run(src, fetch)
            row = self.db.execute("SELECT ok,error,ts FROM ingest_log ORDER BY id DESC LIMIT 1").fetchone()
            self.status[name] = {"ok": bool(row[0]), "new_rows": n, "error": row[1], "ts": row[2]}
        for src, env in KEYS.items():
            if not self.key(src):
                self.status[src] = {"ok": False, "new_rows": 0, "error": f"no {env} set (skipped)", "ts": None}
        return self.status

    def snapshot(self) -> dict:
        rows = self.db.execute(
            "SELECT o.series_id,o.obs_date,o.value,o.ingested_at FROM observation o JOIN (SELECT series_id,MAX(obs_date) d FROM observation "
            "GROUP BY series_id) m ON o.series_id=m.series_id AND o.obs_date=m.d GROUP BY o.series_id ORDER BY o.series_id").fetchall()
        series = [{"id": s, "label": LABELS.get(s, s), "obs_date": d, "value": v, "ingested_at": ing} for s, d, v, ing in rows]
        ok = sum(1 for v in self.status.values() if v["ok"])
        return {"live": bool(series), "series": series, "jobs": self.status, "jobs_ok": ok, "jobs_total": len(self.status),
                "keys_present": {s: bool(self.key(s)) for s in KEYS}, "as_of": self.now().isoformat(),
                "note": "Latest observation per series from public sources; synthetic pipeline data is unaffected and labeled separately."}

    def latest(self, series_id: str) -> tuple[str, float] | None:
        r = self.db.execute("SELECT obs_date,value FROM observation WHERE series_id=? ORDER BY obs_date DESC LIMIT 1", (series_id,)).fetchone()
        return (r[0], r[1]) if r else None

    def start(self, interval_s: float = 3600.0) -> threading.Thread:
        def loop():
            while not self._stop.is_set():
                try:
                    self.refresh_once()
                except Exception as ex:  # noqa: BLE001  never take the app down
                    self.status["_loop"] = {"ok": False, "new_rows": 0, "error": type(ex).__name__, "ts": self.now().isoformat()}
                self._stop.wait(interval_s)
        self._t = threading.Thread(target=loop, daemon=True, name="biasfeed-live")
        self._t.start()
        return self._t

    def stop(self) -> None:
        self._stop.set()
