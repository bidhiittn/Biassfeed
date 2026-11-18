"""Append-only, hash-chained report store (file 02/06). Published reports are never edited; updates are new versions."""
from __future__ import annotations

import hashlib
import json
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS report(
  seq INTEGER PRIMARY KEY AUTOINCREMENT,
  report_key TEXT NOT NULL UNIQUE,          -- instrument|horizon|window_start|version
  content_json TEXT NOT NULL,
  content_hash TEXT NOT NULL,
  prev_hash TEXT NOT NULL,
  published_at TEXT NOT NULL
);
CREATE TRIGGER IF NOT EXISTS report_no_update BEFORE UPDATE ON report
BEGIN SELECT RAISE(ABORT,'reports are immutable'); END;
CREATE TRIGGER IF NOT EXISTS report_no_delete BEFORE DELETE ON report
BEGIN SELECT RAISE(ABORT,'reports are append-only'); END;
"""
GENESIS = "0" * 64


def canonical(obj: dict) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def chain_hash(prev_hash: str, content: dict) -> str:
    body = {k: v for k, v in content.items() if k not in ("hash", "prev_hash")}
    return hashlib.sha256((prev_hash + canonical(body)).encode()).hexdigest()


class ReportStore:
    def __init__(self, path: str = ":memory:"):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.executescript(SCHEMA)

    @staticmethod
    def key(instrument: str, horizon: str, window_start: str, version: int) -> str:
        return f"{instrument}|{horizon}|{window_start}|{version}"

    def head(self) -> str:
        row = self.db.execute("SELECT content_hash FROM report ORDER BY seq DESC LIMIT 1").fetchone()
        return row[0] if row else GENESIS

    def publish(self, report: dict, published_at: str) -> tuple[str, bool]:
        """Exactly-once: a second publish of the same key is a no-op returning the stored hash."""
        k = self.key(report["instrument"], report["horizon"], report["window"]["start"], report["version"])
        row = self.db.execute("SELECT content_hash FROM report WHERE report_key=?", (k,)).fetchone()
        if row:
            return row[0], False
        prev = self.head()
        h = chain_hash(prev, report)
        stored = dict(report, hash=h, prev_hash=prev)
        with self.db:
            self.db.execute(
                "INSERT INTO report(report_key,content_json,content_hash,prev_hash,published_at) VALUES(?,?,?,?,?)",
                (k, canonical(stored), h, prev, published_at),
            )
        return h, True

    def get(self, instrument: str, horizon: str, window_start: str, version: int) -> dict | None:
        row = self.db.execute(
            "SELECT content_json FROM report WHERE report_key=?", (self.key(instrument, horizon, window_start, version),)
        ).fetchone()
        return json.loads(row[0]) if row else None

    def verify_chain(self) -> bool:
        prev = GENESIS
        for content_json, h, p in self.db.execute("SELECT content_json,content_hash,prev_hash FROM report ORDER BY seq"):
            if p != prev or chain_hash(prev, json.loads(content_json)) != h:
                return False
            prev = h
        return True
