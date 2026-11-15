"""Feature store: point-in-time driver construction from stored observations (and event surprises).
Mapping lives in config/series_map.yaml. Drivers that cannot be built are reported as missing (never silently zero)."""
from __future__ import annotations

import datetime as dt
import sqlite3
from pathlib import Path

import yaml

from .engine import DriverInput, robust_z
from .ingest import history_asof

DEFAULT_MAP = Path(__file__).resolve().parents[2] / "config" / "series_map.yaml"


def load_map(path: str | Path = DEFAULT_MAP) -> dict:
    return yaml.safe_load(Path(path).read_text())


def _diffs(h: list[tuple[str, float]], n: int) -> list[tuple[dt.datetime, float]]:
    out = []
    for i in range(n, len(h)):
        d = dt.datetime.combine(dt.date.fromisoformat(h[i][0]), dt.time(16), tzinfo=dt.timezone.utc)
        out.append((d, h[i][1] - h[i - n][1]))
    return out


def compute_drivers(db: sqlite3.Connection, cutoff: dt.datetime, fmap: dict | None = None,
                    lookback: int = 504) -> tuple[list[DriverInput], list[str]]:
    """Returns (drivers, missing_driver_names). z is the n-day change vs its own trailing robust distribution."""
    fmap = fmap or load_map()
    out: list[DriverInput] = []
    missing: list[str] = []
    for name, spec in fmap["drivers"].items():
        if spec.get("source") != "series":
            continue  # event / external drivers are built elsewhere
        a = history_asof(db, spec["series"], cutoff, lookback + 30)
        if spec.get("minus"):
            b = dict(history_asof(db, spec["minus"], cutoff, lookback + 30))
            a = [(d, v - b[d]) for d, v in a if d in b]
        n = int(spec.get("diff_days", 5))
        d = _diffs(a, n)
        if len(d) < 60:
            missing.append(name)
            continue
        last_t, last_v = d[-1]
        z = robust_z(last_v, d[:-1], last_t, lookback) * float(spec.get("sign", 1))
        obs_at = dt.datetime.combine(dt.date.fromisoformat(a[-1][0]), dt.time(16), tzinfo=cutoff.tzinfo or dt.timezone.utc)
        out.append(DriverInput(name, z, min(obs_at, cutoff)))
    return out, missing


def event_surprise_driver(db: sqlite3.Connection, name: str, kinds: tuple[str, ...], cutoff: dt.datetime) -> DriverInput | None:
    """Sum of surprise_z of events of `kinds` released at or before cutoff in the last 24h (clipped to [-3,3])."""
    rows = db.execute("SELECT release_ts, surprise_z FROM event WHERE name IN (%s) AND release_ts<=? AND release_ts>? "
                      "AND surprise_z IS NOT NULL ORDER BY release_ts" % ",".join("?" * len(kinds)),
                      (*kinds, cutoff.timestamp(), cutoff.timestamp() - 86400)).fetchall()
    if not rows:
        return None
    z = max(-3.0, min(3.0, sum(r[1] for r in rows)))
    return DriverInput(name, z, dt.datetime.fromtimestamp(rows[-1][0], cutoff.tzinfo or dt.timezone.utc))
