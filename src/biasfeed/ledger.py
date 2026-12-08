"""Run/outcome ledger (SQLite). Mirrors bias_run / outcome / override_log from file 02; point-in-time queries only."""
from __future__ import annotations

import datetime as dt
import json
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS bias_run(report_key TEXT PRIMARY KEY, instrument TEXT, horizon TEXT, trade_date TEXT,
  window_start TEXT, window_end TEXT, window_end_ts REAL, cutoff_ts REAL, version INT, model_id TEXT,
  composite REAL, direction TEXT, score REAL, raw_label TEXT, label TEXT, p_correct REAL, regime TEXT,
  event_day INT, shadow INT, contributions_json TEXT, pillars_json TEXT, week TEXT);
CREATE TABLE IF NOT EXISTS outcome(report_key TEXT PRIMARY KEY, ret REAL, implied REAL, grade TEXT, signed_std REAL,
  mfe REAL, mae REAL, graded_ts REAL);
CREATE TABLE IF NOT EXISTS override_log(id INTEGER PRIMARY KEY AUTOINCREMENT, report_key TEXT, user TEXT, ts TEXT,
  reason TEXT, before_json TEXT, after_json TEXT);
CREATE TABLE IF NOT EXISTS flag(name TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS coverage_request(symbol TEXT PRIMARY KEY, status TEXT, n INT, first_ts TEXT, last_ts TEXT);
CREATE INDEX IF NOT EXISTS i_run ON bias_run(instrument, horizon, window_end_ts);
"""
GRADE_LAG = dt.timedelta(minutes=15)


class Ledger:
    def __init__(self, path: str = ":memory:"):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    def add_run(self, **r) -> None:
        r = dict(r)
        r["contributions_json"] = json.dumps(r.pop("contributions", {}))
        r["pillars_json"] = json.dumps(r.pop("pillars", {}))
        cols = ",".join(r)
        with self.db:
            self.db.execute(f"INSERT OR IGNORE INTO bias_run({cols}) VALUES({','.join('?' * len(r))})", tuple(r.values()))

    def ungraded(self, now: dt.datetime, shadow: int | None = None) -> list[sqlite3.Row]:
        q = ("SELECT * FROM bias_run r WHERE window_end_ts + ? <= ? AND NOT EXISTS "
             "(SELECT 1 FROM outcome o WHERE o.report_key=r.report_key)")
        args = [GRADE_LAG.total_seconds(), now.timestamp()]
        if shadow is not None:
            q += " AND shadow=?"
            args.append(shadow)
        return self.db.execute(q, args).fetchall()

    def add_outcome(self, key: str, ret: float, implied: float, grade: str, signed_std, mfe, mae, graded_ts: float) -> None:
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO outcome VALUES(?,?,?,?,?,?,?,?)",
                            (key, ret, implied, grade, signed_std, mfe, mae, graded_ts))

    def count_published(self, model_id: str, before_ts: float) -> int:
        return self.db.execute("SELECT COUNT(*) FROM bias_run WHERE model_id=? AND shadow=0 AND cutoff_ts<?",
                               (model_id, before_ts)).fetchone()[0]

    def graded(self, before_ts: float, horizon: str | None = None, model_id: str | None = None,
               shadow: int = 0) -> list[sqlite3.Row]:
        q = ("SELECT r.*, o.ret, o.implied, o.grade, o.signed_std, o.mfe, o.mae FROM bias_run r JOIN outcome o USING(report_key) "
             "WHERE o.graded_ts<=? AND r.shadow=?")
        args: list = [before_ts, shadow]
        if horizon:
            q += " AND r.horizon=?"
            args.append(horizon)
        if model_id:
            q += " AND r.model_id=?"
            args.append(model_id)
        return self.db.execute(q, args).fetchall()

    def last_run(self, instrument: str, horizon: str, before_end_ts: float, model_id: str | None = None):
        q = ("SELECT * FROM bias_run WHERE instrument=? AND horizon=? AND window_end_ts<? AND shadow=0 "
             + ("AND model_id=? " if model_id else "") + "ORDER BY window_end_ts DESC, version DESC LIMIT 1")
        args = (instrument, horizon, before_end_ts) + ((model_id,) if model_id else ())
        return self.db.execute(q, args).fetchone()

    def latest_other(self, instrument: str, horizon: str, cutoff_ts: float, model_id: str | None = None):
        """Most recent published call for `horizon` made at or before the cutoff whose window has not ended."""
        q = ("SELECT * FROM bias_run WHERE instrument=? AND horizon=? AND cutoff_ts<=? AND window_end_ts>? AND shadow=0 "
             + ("AND model_id=? " if model_id else "") + "ORDER BY cutoff_ts DESC, version DESC LIMIT 1")
        args = (instrument, horizon, cutoff_ts, cutoff_ts) + ((model_id,) if model_id else ())
        return self.db.execute(q, args).fetchone()

    def final_rows(self, model_id: str | None = None, shadow: int = 0) -> list[sqlite3.Row]:
        """Graded rows, latest version per (instrument, horizon, window) only (graded as finally published)."""
        q = ("SELECT r.*, o.ret, o.implied, o.grade, o.signed_std, o.mfe, o.mae FROM bias_run r JOIN outcome o USING(report_key) "
             "WHERE r.shadow=? AND r.version=(SELECT MAX(version) FROM bias_run x WHERE x.instrument=r.instrument "
             "AND x.horizon=r.horizon AND x.window_start=r.window_start AND x.shadow=r.shadow)")
        args: list = [shadow]
        if model_id:
            q += " AND r.model_id=?"
            args.append(model_id)
        return self.db.execute(q + " ORDER BY r.window_end_ts", args).fetchall()

    def set_flag(self, name: str, value: str) -> None:
        with self.db:
            self.db.execute("INSERT INTO flag VALUES(?,?) ON CONFLICT(name) DO UPDATE SET value=excluded.value", (name, value))

    def flag(self, name: str, default: str = "0") -> str:
        r = self.db.execute("SELECT value FROM flag WHERE name=?", (name,)).fetchone()
        return r[0] if r else default

    def request_coverage(self, symbol: str, status: str, ts: str) -> int:
        with self.db:
            self.db.execute("INSERT INTO coverage_request VALUES(?,?,1,?,?) ON CONFLICT(symbol) DO UPDATE SET n=n+1, last_ts=excluded.last_ts",
                            (symbol, status, ts, ts))
        return self.db.execute("SELECT n FROM coverage_request WHERE symbol=?", (symbol,)).fetchone()[0]

    def coverage_requests(self) -> list[dict]:
        return [dict(r) for r in self.db.execute("SELECT * FROM coverage_request ORDER BY n DESC, symbol")]
