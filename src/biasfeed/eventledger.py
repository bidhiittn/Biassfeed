"""T1 event ledger: pre-registered bias per event, frozen before the event, graded after.

Point-in-time discipline: a pre-event bias can be stored once, only before the event time, and
is never editable. Verdicts are graded against that frozen bias, never against a later opinion.
"""
from __future__ import annotations

import datetime as dt
import json
import sqlite3

KINDS = ("data", "fed", "election", "auction", "earnings", "other")
DIRECTIONS = ("bullish", "bearish", "neutral")
Z_CLIP = 5.0

_SCHEMA = """
CREATE TABLE IF NOT EXISTS event_ledger(
  event_id TEXT PRIMARY KEY, name TEXT NOT NULL,
  kind TEXT NOT NULL CHECK(kind IN ('data','fed','election','auction','earnings','other')),
  ts TEXT NOT NULL, importance INTEGER NOT NULL, consensus REAL, prior REAL, actual REAL,
  surprise_z REAL, instruments TEXT NOT NULL DEFAULT '[]', pre_bias_json TEXT, verdict_json TEXT);
"""


def _iso(t: dt.datetime) -> str:
    if t.tzinfo is None:
        raise ValueError("naive datetime rejected; use timezone-aware timestamps")
    return t.astimezone(dt.UTC).isoformat()


class EventLedger:
    def __init__(self, path: str = ":memory:"):
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(_SCHEMA)

    def _row(self, event_id: str) -> sqlite3.Row:
        r = self.db.execute("SELECT * FROM event_ledger WHERE event_id=?", (event_id,)).fetchone()
        if r is None:
            raise KeyError(event_id)
        return r

    def add_event(self, event_id: str, name: str, kind: str, ts: dt.datetime, importance: int,
                  consensus: float | None = None, prior: float | None = None,
                  instruments: tuple[str, ...] = ()) -> None:
        if kind not in KINDS:
            raise ValueError(f"kind must be one of {KINDS}")
        if not 1 <= importance <= 3:
            raise ValueError("importance must be 1..3")
        self.db.execute(
            "INSERT INTO event_ledger(event_id,name,kind,ts,importance,consensus,prior,instruments)"
            " VALUES(?,?,?,?,?,?,?,?)",
            (event_id, name, kind, _iso(ts), importance, consensus, prior, json.dumps(list(instruments))))
        self.db.commit()

    def set_pre_bias(self, event_id: str, bias: dict[str, str], now: dt.datetime) -> None:
        """Store the pre-event bias once, strictly before the event; frozen afterwards."""
        r = self._row(event_id)
        if r["pre_bias_json"] is not None:
            raise ValueError("pre-bias is frozen and cannot be changed")
        if _iso(now) >= r["ts"]:
            raise ValueError("pre-bias must be stored before the event")
        bad = {k: v for k, v in bias.items() if v not in DIRECTIONS}
        if bad:
            raise ValueError(f"invalid directions: {bad}")
        self.db.execute("UPDATE event_ledger SET pre_bias_json=? WHERE event_id=?",
                        (json.dumps(bias, sort_keys=True), event_id))
        self.db.commit()

    def record_actual(self, event_id: str, actual: float, sigma: float) -> float:
        """z = (actual - consensus) / sigma, clipped to +-5. Returns z."""
        r = self._row(event_id)
        if r["consensus"] is None:
            raise ValueError("no consensus stored; surprise undefined")
        if sigma <= 0:
            raise ValueError("sigma must be positive")
        z = max(-Z_CLIP, min(Z_CLIP, (actual - r["consensus"]) / sigma))
        self.db.execute("UPDATE event_ledger SET actual=?, surprise_z=? WHERE event_id=?", (actual, z, event_id))
        self.db.commit()
        return z

    def post_verdict(self, event_id: str, realized_ret_pct: dict[str, float], band_pct: dict[str, float]) -> dict:
        """Grade each instrument against the frozen pre-bias. right / wrong / flat.

        bullish: ret > band right, ret < -band wrong, else flat. bearish mirrors it.
        neutral: |ret| <= band right, else wrong. Refuses when no pre-bias was stored.
        """
        r = self._row(event_id)
        if r["pre_bias_json"] is None:
            raise ValueError("no stored pre-bias; cannot grade after the fact")
        pre = json.loads(r["pre_bias_json"])
        out: dict[str, str] = {}
        for inst, bias in pre.items():
            if inst not in realized_ret_pct or inst not in band_pct:
                continue  # missing is never zero-filled
            ret, band = realized_ret_pct[inst], band_pct[inst]
            if bias == "neutral":
                out[inst] = "right" if abs(ret) <= band else "wrong"
            else:
                s = 1 if bias == "bullish" else -1
                out[inst] = "right" if s * ret > band else "wrong" if s * ret < -band else "flat"
        self.db.execute("UPDATE event_ledger SET verdict_json=? WHERE event_id=?",
                        (json.dumps(out, sort_keys=True), event_id))
        self.db.commit()
        return out

    def get(self, event_id: str) -> dict:
        r = dict(self._row(event_id))
        for k in ("instruments", "pre_bias_json", "verdict_json"):
            r[k] = json.loads(r[k]) if r[k] else None
        return r

    def next_catalysts(self, asof: dt.datetime, n: int = 3) -> list[dict]:
        """Next 1-3 events strictly after the evidence cutoff, soonest first, importance breaks ties."""
        n = max(1, min(3, n))
        rows = self.db.execute(
            "SELECT event_id,name,kind,ts,importance FROM event_ledger WHERE ts > ? "
            "ORDER BY ts ASC, importance DESC, event_id ASC LIMIT ?", (_iso(asof), n)).fetchall()
        return [dict(r) for r in rows]
