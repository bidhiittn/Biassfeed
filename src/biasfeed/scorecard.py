"""T10 thesis scorecard: every published call is recorded, graded at horizon end, and scored.

Grading is pre-registered: direction and band are fixed at record time. Probability means
P(direction is correct). Brier outcome: hit = 1, anything else (miss or flat) = 0.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import sqlite3

DIRECTIONS = ("bullish", "bearish", "neutral")
HORIZONS = ("overnight", "rth", "daily", "weekly")
MIN_N_FOR_WEIGHT = 30
BRIER_REF = 0.25  # coin flip

_SCHEMA = """
CREATE TABLE IF NOT EXISTS thesis(
  id INTEGER PRIMARY KEY AUTOINCREMENT, asset TEXT NOT NULL, horizon TEXT NOT NULL,
  direction TEXT NOT NULL, probability REAL NOT NULL, invalidation TEXT NOT NULL, band REAL NOT NULL,
  catalysts TEXT NOT NULL, inputs TEXT NOT NULL, modules TEXT NOT NULL, created TEXT NOT NULL,
  end TEXT NOT NULL, open_px REAL NOT NULL, grade TEXT, ret REAL, mfe REAL, mae REAL,
  invalidated INTEGER, brier REAL);
"""


def _iso(t: dt.datetime) -> str:
    if t.tzinfo is None:
        raise ValueError("naive datetime rejected")
    return t.astimezone(dt.UTC).isoformat()


def grade_return(direction: str, ret: float, band: float) -> str:
    """Directional: hit if signed ret > band, miss if < -band, else flat.
    Neutral: hit if |ret| <= band, miss if > 4*band, else flat."""
    if direction == "neutral":
        a = abs(ret)
        return "hit" if a <= band else "miss" if a > 4 * band else "flat"
    s = ret if direction == "bullish" else -ret
    return "hit" if s > band else "miss" if s < -band else "flat"


class Scorecard:
    def __init__(self, path: str = ":memory:"):
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(_SCHEMA)

    def record(self, asset: str, horizon: str, direction: str, probability: float, invalidation: str,
               band: float, catalysts: list[str], inputs: dict, modules: list[str],
               created: dt.datetime, end: dt.datetime, open_px: float,
               invalidation_level: float | None = None, invalidation_side: str | None = None) -> int:
        if direction not in DIRECTIONS or horizon not in HORIZONS:
            raise ValueError("bad direction or horizon")
        if not 0.0 <= probability <= 1.0:
            raise ValueError("probability must be in [0,1]")
        if band <= 0 or open_px <= 0:
            raise ValueError("band and open_px must be positive")
        if not invalidation.strip():
            raise ValueError("a thesis needs a stated invalidation")
        if _iso(end) <= _iso(created):
            raise ValueError("end must be after created")
        if invalidation_side not in (None, "above", "below"):
            raise ValueError("invalidation_side must be above/below")
        inv = json.dumps({"text": invalidation, "level": invalidation_level, "side": invalidation_side})
        cur = self.db.execute(
            "INSERT INTO thesis(asset,horizon,direction,probability,invalidation,band,catalysts,inputs,"
            "modules,created,end,open_px) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            (asset, horizon, direction, probability, inv, band, json.dumps(catalysts),
             json.dumps(inputs, sort_keys=True), json.dumps(sorted(modules)), _iso(created), _iso(end), open_px))
        self.db.commit()
        return cur.lastrowid

    def grade_due(self, asof: dt.datetime, path_px: dict[int, list[float]]) -> list[int]:
        """Grade every ungraded thesis whose end <= asof. `path_px[id]` = closes from open to end
        (last element is the end price). Theses without a path stay open (never guessed)."""
        done: list[int] = []
        rows = self.db.execute("SELECT * FROM thesis WHERE grade IS NULL AND end <= ?", (_iso(asof),)).fetchall()
        for r in rows:
            px = path_px.get(r["id"])
            if not px:
                continue
            ret = px[-1] / r["open_px"] - 1.0
            sgn = 1 if r["direction"] == "bullish" else -1 if r["direction"] == "bearish" else 0
            excursions = [(p / r["open_px"] - 1.0) * sgn for p in px] if sgn else [0.0]
            grade = grade_return(r["direction"], ret, r["band"])
            inv = json.loads(r["invalidation"])
            breached = 0
            if inv["level"] is not None and inv["side"]:
                breached = int(any(p > inv["level"] if inv["side"] == "above" else p < inv["level"] for p in px))
            brier = (r["probability"] - (1.0 if grade == "hit" else 0.0)) ** 2
            self.db.execute(
                "UPDATE thesis SET grade=?, ret=?, mfe=?, mae=?, invalidated=?, brier=? WHERE id=?",
                (grade, ret, max(excursions), min(excursions), breached, brier, r["id"]))
            done.append(r["id"])
        self.db.commit()
        return done

    def _graded(self) -> list[sqlite3.Row]:
        return self.db.execute("SELECT * FROM thesis WHERE grade IS NOT NULL").fetchall()

    def hit_rates(self, by: str = "horizon") -> dict[str, dict]:
        if by not in ("horizon", "module"):
            raise ValueError("by must be horizon or module")
        acc: dict[str, list[str]] = {}
        for r in self._graded():
            keys = [r["horizon"]] if by == "horizon" else json.loads(r["modules"])
            for k in keys:
                acc.setdefault(k, []).append(r["grade"])
        return {k: {"n": len(g), "hits": g.count("hit"), "hit_rate": g.count("hit") / len(g)} for k, g in acc.items()}

    def module_weights(self) -> dict[str, float]:
        """clip(1 + Brier skill vs 0.25, 0.3, 1.5); exactly 1.0 until a module has 30 graded theses."""
        acc: dict[str, list[float]] = {}
        for r in self._graded():
            for m in json.loads(r["modules"]):
                acc.setdefault(m, []).append(r["brier"])
        out = {}
        for m, bs in acc.items():
            if len(bs) < MIN_N_FOR_WEIGHT:
                out[m] = 1.0
            else:
                skill = 1.0 - (sum(bs) / len(bs)) / BRIER_REF
                out[m] = max(0.3, min(1.5, 1.0 + skill))
        return out

    def validate_recap_claim(self, text: str, asset: str, horizon: str, asof: dt.datetime) -> tuple[bool, str]:
        """Reject 'came in as expected' style claims unless a prior call existed before `asof`."""
        if not re.search(r"\b(as expected|in line with (our|the) (call|bias)|as we (called|flagged))\b", text, re.I):
            return True, "no outcome claim"
        n = self.db.execute("SELECT COUNT(*) FROM thesis WHERE asset=? AND horizon=? AND created < ?",
                            (asset, horizon, _iso(asof))).fetchone()[0]
        return (True, "prior call on record") if n else (False, "claims an expected outcome with no stored prior call")
