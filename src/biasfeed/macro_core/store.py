"""SQLite persistence: map_event, map_snapshot, map_score, map_regime (schemas portable to Postgres)."""
from __future__ import annotations

import datetime as dt
import json
import sqlite3

from .types import Channel, CountryScore, Family, Horizon, MacroEvent, SourceRef

_SCHEMA = """
CREATE TABLE IF NOT EXISTS map_event(id TEXT PRIMARY KEY, family TEXT NOT NULL, t_event TEXT NOT NULL, body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS map_snapshot(snapshot_id TEXT PRIMARY KEY, as_of TEXT NOT NULL, horizon TEXT NOT NULL,
  lens TEXT NOT NULL, meta TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS map_score(snapshot_id TEXT NOT NULL, iso3 TEXT NOT NULL, impact REAL NOT NULL,
  direction REAL NOT NULL, has_data INTEGER NOT NULL, body TEXT NOT NULL, PRIMARY KEY(snapshot_id, iso3));
CREATE TABLE IF NOT EXISTS map_regime(snapshot_id TEXT PRIMARY KEY, name TEXT NOT NULL, body TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS ix_score_iso ON map_score(iso3);
CREATE INDEX IF NOT EXISTS ix_snap_asof ON map_snapshot(as_of, horizon);
"""


def event_to_dict(e: MacroEvent) -> dict:
    return {"id": e.id, "family": e.family.value, "title": e.title, "iso3_primary": list(e.iso3_primary),
            "iso3_affected": list(e.iso3_affected), "t_event": e.t_event.astimezone(dt.UTC).isoformat(),
            "magnitude": e.magnitude, "direction": e.direction, "confidence": e.confidence, "half_life_h": e.half_life_h,
            "channel": e.channel.value, "subfamily": e.subfamily, "scheduled": e.scheduled, "structural": e.structural,
            "synthetic": e.synthetic, "sources": [vars(s) for s in e.sources]}


def event_from_dict(d: dict) -> MacroEvent:
    return MacroEvent(
        id=d["id"], family=Family(d["family"]), title=d["title"], iso3_primary=tuple(d["iso3_primary"]),
        iso3_affected=tuple(d["iso3_affected"]), t_event=dt.datetime.fromisoformat(d["t_event"]), magnitude=d["magnitude"],
        direction=d["direction"], confidence=d["confidence"], half_life_h=d["half_life_h"], channel=Channel(d["channel"]),
        subfamily=d["subfamily"], scheduled=d["scheduled"], structural=d["structural"], synthetic=d["synthetic"],
        sources=tuple(SourceRef(**s) for s in d["sources"]))


class MapStore:
    def __init__(self, path: str = ":memory:"):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.executescript(_SCHEMA)

    def put_events(self, events: list[MacroEvent]) -> None:
        self.db.executemany("INSERT OR REPLACE INTO map_event VALUES(?,?,?,?)",
                            [(e.id, e.family.value, e.t_event.astimezone(dt.UTC).isoformat(), json.dumps(event_to_dict(e))) for e in events])
        self.db.commit()

    def events(self, start: dt.datetime | None = None, end: dt.datetime | None = None) -> list[MacroEvent]:
        q, a = "SELECT body FROM map_event WHERE 1=1", []
        if start:
            q, a = q + " AND t_event>=?", [*a, start.astimezone(dt.UTC).isoformat()]
        if end:
            q, a = q + " AND t_event<=?", [*a, end.astimezone(dt.UTC).isoformat()]
        return [event_from_dict(json.loads(r[0])) for r in self.db.execute(q + " ORDER BY t_event, id", a)]

    def put_snapshot(self, snapshot_id: str, as_of: dt.datetime, horizon: Horizon, lens: str, meta: dict,
                     scores: dict[str, CountryScore], regime: dict | None = None) -> None:
        self.db.execute("INSERT OR REPLACE INTO map_snapshot VALUES(?,?,?,?,?)",
                        (snapshot_id, as_of.astimezone(dt.UTC).isoformat(), horizon.value, lens, json.dumps(meta, sort_keys=True)))
        self.db.execute("DELETE FROM map_score WHERE snapshot_id=?", (snapshot_id,))
        rows = []
        for iso, s in scores.items():
            if s.impact == 0 and s.has_data:
                continue  # quiet covered countries are implied; keeps snapshots small
            body = {"primary": s.primary_impact, "spillover": s.spillover_impact,
                    "drivers": [{"kind": d.kind, "title": d.title, "points": d.points, "share": d.share, "event_id": d.event_id,
                                 "edge_type": d.edge_type, "source_iso3": d.source_iso3,
                                 "family": d.family.value if d.family else None} for d in s.drivers],
                    "family": {k.value: v for k, v in s.family_contrib.items()}}
            rows.append((snapshot_id, iso, s.impact, s.direction, int(s.has_data), json.dumps(body)))
        self.db.executemany("INSERT INTO map_score VALUES(?,?,?,?,?,?)", rows)
        if regime is not None:
            self.db.execute("INSERT OR REPLACE INTO map_regime VALUES(?,?,?)", (snapshot_id, regime["name"], json.dumps(regime)))
        self.db.commit()

    def snapshot(self, snapshot_id: str) -> dict | None:
        r = self.db.execute("SELECT as_of,horizon,lens,meta FROM map_snapshot WHERE snapshot_id=?", (snapshot_id,)).fetchone()
        if not r:
            return None
        scores = {iso: {"impact": i, "direction": d, "has_data": bool(h), **json.loads(b)} for iso, i, d, h, b in
                  self.db.execute("SELECT iso3,impact,direction,has_data,body FROM map_score WHERE snapshot_id=?", (snapshot_id,))}
        reg = self.db.execute("SELECT body FROM map_regime WHERE snapshot_id=?", (snapshot_id,)).fetchone()
        return {"snapshot_id": snapshot_id, "as_of": r[0], "horizon": r[1], "lens": r[2], "meta": json.loads(r[3]),
                "scores": scores, "regime": json.loads(reg[0]) if reg else None}

    def history(self, iso3: str, horizon: Horizon, limit: int = 200) -> list[dict]:
        q = ("SELECT s.as_of, c.impact, c.direction FROM map_score c JOIN map_snapshot s USING(snapshot_id) "
             "WHERE c.iso3=? AND s.horizon=? ORDER BY s.as_of DESC LIMIT ?")
        return [{"as_of": a, "impact": i, "direction": d} for a, i, d in self.db.execute(q, (iso3, horizon.value, limit))]
