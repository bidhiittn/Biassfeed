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


INSTR_ASSET_CLASS = {"ES": "equities", "NQ": "equities", "RTY": "equities", "GC": "commodities"}


def research_driver(db: sqlite3.Connection, instrument: str, cutoff: dt.datetime, modes=None) -> DriverInput | None:
    """Research synthesis (29 sources) as a driver: z = 3 x price-bias signal. None when there is no ingested evidence."""
    from .research import research_signal
    sig = research_signal(db, INSTR_ASSET_CLASS[instrument], cutoff.date(), modes)
    if not sig.contributions:
        return None
    last = db.execute("SELECT MAX(published) FROM research_doc WHERE published<=?", (cutoff.date().isoformat(),)).fetchone()[0]
    obs = dt.datetime.combine(dt.date.fromisoformat(last), dt.time(12), tzinfo=cutoff.tzinfo or dt.timezone.utc)
    return DriverInput("research_signal", 3.0 * sig.value, min(obs, cutoff))


def consumer_driver(values: dict, history: dict, cutoff: dt.datetime) -> tuple[DriverInput | None, dict]:
    from .consumer import consumer_health, driver_z
    r = consumer_health(values, history)
    if r["coverage"] < 0.5:  # refuse to build a composite from under half of the weight
        return None, r
    return DriverInput("consumer_strength", driver_z(r["score"]), cutoff), r


def policy_gap_driver(implied_rate: float, rules: dict, observed_at: dt.datetime) -> DriverInput:
    from .fed import policy_gap_bp
    gap = policy_gap_bp(implied_rate, rules)["mean"]
    return DriverInput("policy_gap", max(-3.0, min(3.0, gap / 40.0)), observed_at)


def fed_communication_driver(items: list, observed_at: dt.datetime) -> DriverInput:
    from .fed import communication_surprise
    return DriverInput("fed_communication", 3.0 * communication_surprise(items), observed_at)
