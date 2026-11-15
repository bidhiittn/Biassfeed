"""Ingestion runner: connector -> raw payload archive (hash-deduped) -> vintage-aware observations -> health.
Idempotent; never overwrites history (a revision is a new row with a later realtime_start)."""
from __future__ import annotations

import datetime as dt
import sqlite3
from dataclasses import dataclass

from .cmecal import NY
from .connectors.base import RawBatch
from .snapshot import connect

# availability lag after realtime_start 00:00 ET (hours): when the value is actually knowable
LAG_H = {"treasury_par": 19.0, "treasury_real": 19.0, "nyfed_sofr": 9.0, "fred": 24.0}


@dataclass(frozen=True)
class SeriesSpec:
    id: str
    max_age_hours: float
    critical: bool = True


DEFAULT_SPECS = {
    "UST_PAR_2YR": SeriesSpec("UST_PAR_2YR", 100), "UST_PAR_10YR": SeriesSpec("UST_PAR_10YR", 100),
    "UST_REAL_10YR": SeriesSpec("UST_REAL_10YR", 100), "SOFR": SeriesSpec("SOFR", 100),
    "BAMLH0A0HYM2": SeriesSpec("BAMLH0A0HYM2", 100), "DTWEXBGS": SeriesSpec("DTWEXBGS", 150, False),
    "THREEFYTP10": SeriesSpec("THREEFYTP10", 150, False),
}


def avail_ts(realtime_start: str, source: str) -> float:
    d = dt.date.fromisoformat(realtime_start)
    return (dt.datetime.combine(d, dt.time(0), tzinfo=NY) + dt.timedelta(hours=LAG_H.get(source, 24.0))).timestamp()


class Ingestor:
    def __init__(self, db: sqlite3.Connection | None = None):
        self.db = db or connect()

    def store(self, batch: RawBatch, source: str | None = None) -> int:
        src = source or batch.source
        now = dt.datetime.now(dt.timezone.utc).isoformat()
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO raw_payload VALUES(?,?,?,?,?)",
                            (batch.raw_hash, src, batch.url, batch.fetched_at.isoformat(), batch.payload))
            before = self.db.total_changes
            self.db.executemany(
                "INSERT OR IGNORE INTO observation VALUES(?,?,?,?,?,?,?,?)",
                [(r["series_id"], r["obs_date"], r["value"], r["realtime_start"], r["realtime_end"], now, batch.raw_hash,
                  avail_ts(r["realtime_start"], src)) for r in batch.rows])
            n = self.db.total_changes - before
            self.db.execute("INSERT INTO ingest_log(source,ts,ok,n_rows,error) VALUES(?,?,?,?,?)", (src, now, 1, n, None))
        return n

    def run(self, source: str, fetch) -> int:
        """Run one connector fetch; failures are logged and never raise (the pipeline degrades via health())."""
        try:
            return self.store(fetch(), source)
        except Exception as ex:  # noqa: BLE001
            with self.db:
                self.db.execute("INSERT INTO ingest_log(source,ts,ok,n_rows,error) VALUES(?,?,?,?,?)",
                                (source, dt.datetime.now(dt.timezone.utc).isoformat(), 0, 0, type(ex).__name__))
            return 0


def history_asof(db: sqlite3.Connection, series_id: str, cutoff: dt.datetime, n: int = 600) -> list[tuple[str, float]]:
    """(obs_date, value) as KNOWN at cutoff: per obs_date the latest vintage with avail_ts <= cutoff."""
    rows = db.execute(
        "SELECT obs_date, value FROM observation o WHERE series_id=? AND avail_ts<=? AND realtime_start="
        "(SELECT MAX(realtime_start) FROM observation x WHERE x.series_id=o.series_id AND x.obs_date=o.obs_date AND x.avail_ts<=?) "
        "ORDER BY obs_date DESC LIMIT ?", (series_id, cutoff.timestamp(), cutoff.timestamp(), n)).fetchall()
    return [(r[0], r[1]) for r in reversed(rows)]


def health(db: sqlite3.Connection, now: dt.datetime, specs: dict[str, SeriesSpec] | None = None) -> dict:
    out = {}
    for sid, sp in (specs or DEFAULT_SPECS).items():
        h = history_asof(db, sid, now, 1)
        if not h:
            out[sid] = {"last_obs": None, "age_hours": None, "stale": True, "critical": sp.critical}
            continue
        last = dt.datetime.combine(dt.date.fromisoformat(h[-1][0]), dt.time(16), tzinfo=NY)
        age = (now - last).total_seconds() / 3600
        out[sid] = {"last_obs": h[-1][0], "age_hours": round(age, 1), "stale": age > sp.max_age_hours, "critical": sp.critical}
    return out


def data_quality(report: dict) -> float:
    """1.0 healthy; 0.5 if any critical series is stale/missing (engine caps conviction at Low)."""
    return 0.5 if any(v["stale"] and v["critical"] for v in report.values()) else 1.0
