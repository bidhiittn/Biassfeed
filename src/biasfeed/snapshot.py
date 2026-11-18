"""Point-in-time snapshot store + cadence for consensus and market-implied pricing (file 02 s2.3, file 09 s6).

The snapshot history cannot be reconstructed later: this is the day-1 asset. Schedules:
every 5 minutes pre-event, every 60 seconds from 5 minutes before to 5 minutes after a release.
"""
from __future__ import annotations

import datetime as dt
import sqlite3
from collections.abc import Callable, Iterable

SCHEMA = """
CREATE TABLE IF NOT EXISTS market_implied_snapshot(captured_at TEXT, item TEXT, value REAL, source TEXT,
  PRIMARY KEY(captured_at,item));
CREATE TABLE IF NOT EXISTS consensus_snapshot(event_id TEXT, captured_at TEXT, consensus_median REAL,
  consensus_low REAL, consensus_high REAL, n INTEGER, source TEXT, PRIMARY KEY(event_id,captured_at));
CREATE TABLE IF NOT EXISTS observation(series_id TEXT, obs_date TEXT, value REAL, realtime_start TEXT,
  realtime_end TEXT, ingested_at TEXT, raw_ref TEXT, avail_ts REAL, PRIMARY KEY(series_id,obs_date,realtime_start));
CREATE TABLE IF NOT EXISTS raw_payload(hash TEXT PRIMARY KEY, source TEXT, url TEXT, fetched_at TEXT, payload BLOB);
CREATE TABLE IF NOT EXISTS ingest_log(id INTEGER PRIMARY KEY AUTOINCREMENT, source TEXT, ts TEXT, ok INT, n_rows INT, error TEXT);
CREATE TABLE IF NOT EXISTS analysis(key TEXT PRIMARY KEY, task TEXT, model TEXT, created_at TEXT, response_json TEXT);
"""


EVENT_SCHEMA = """
CREATE TABLE IF NOT EXISTS event(id TEXT PRIMARY KEY, name TEXT, release_ts REAL, importance TEXT, consensus REAL,
  prior REAL, actual REAL, surprise_z REAL, source TEXT);
"""


def connect(path: str = ":memory:") -> sqlite3.Connection:
    db = sqlite3.connect(path, check_same_thread=False)
    db.executescript(SCHEMA)
    db.executescript(EVENT_SCHEMA)
    return db


def snapshot_times(event_ts: dt.datetime, lead: dt.timedelta = dt.timedelta(minutes=60)) -> list[dt.datetime]:
    """5-min cadence from event-lead to event-5min, 60-s cadence from event-5min to event+5min."""
    out: list[dt.datetime] = []
    t = event_ts - lead
    while t < event_ts - dt.timedelta(minutes=5):
        out.append(t)
        t += dt.timedelta(minutes=5)
    t = event_ts - dt.timedelta(minutes=5)
    while t <= event_ts + dt.timedelta(minutes=5):
        out.append(t)
        t += dt.timedelta(seconds=60)
    return out


def record_market_implied(db: sqlite3.Connection, captured_at: dt.datetime, items: dict[str, float], source: str) -> int:
    ts = captured_at.astimezone(dt.UTC).isoformat()
    with db:
        db.executemany(
            "INSERT OR IGNORE INTO market_implied_snapshot VALUES(?,?,?,?)",
            [(ts, k, float(v), source) for k, v in items.items()],
        )
    return len(items)


def record_consensus(db: sqlite3.Connection, event_id: str, captured_at: dt.datetime, median: float,
                     low: float | None, high: float | None, n: int | None, source: str) -> None:
    with db:
        db.execute(
            "INSERT OR IGNORE INTO consensus_snapshot VALUES(?,?,?,?,?,?,?)",
            (event_id, captured_at.astimezone(dt.UTC).isoformat(), median, low, high, n, source),
        )


def consensus_asof(db: sqlite3.Connection, event_id: str, asof: dt.datetime) -> float | None:
    """Last consensus captured at or before `asof` (no look-ahead)."""
    row = db.execute(
        "SELECT consensus_median FROM consensus_snapshot WHERE event_id=? AND captured_at<=? ORDER BY captured_at DESC LIMIT 1",
        (event_id, asof.astimezone(dt.UTC).isoformat()),
    ).fetchone()
    return row[0] if row else None


def run_due(db: sqlite3.Connection, now: dt.datetime, schedule: Iterable[dt.datetime],
            fetch: Callable[[], dict[str, float]], source: str, done: set[dt.datetime]) -> int:
    """Take every snapshot that is due and not yet taken (idempotent; safe to re-run)."""
    n = 0
    for t in schedule:
        if t <= now and t not in done:
            record_market_implied(db, now, fetch(), source)
            done.add(t)
            n += 1
    return n

