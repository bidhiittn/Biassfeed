"""SYNTHETIC research documents across all 29 sources (titles are prefixed [SYNTHETIC]); exercises the research pipeline and UI."""
from __future__ import annotations

import datetime as dt
import random
import re

from . import research
from .sources import PRIMARY, SOURCES

UP = ["rose and remains elevated", "increased further this quarter", "tightened materially"]
DOWN = ["declined sharply and eased", "fell back as pressures subsided", "was reduced materially"]
PERSONA = {"A": "market-plumbing", "B": "policy", "C": "academic", "D": "strategy"}


def _kw(m: dict, rng: random.Random) -> str:
    return re.sub(r"\\[bB]|\\", "", rng.choice(m["kw"])).strip()


def seed_research(db, today: dt.date, seed: int = 3, per_source: int = 2, lookback_days: int = 110) -> dict:
    rng, lib = random.Random(seed), research.load_library()
    ids = sorted(lib)
    out = {"docs": 0, "alerts": 0}
    docs = []
    for s in SOURCES:
        for k in range(per_source):
            mech = rng.choice(ids) if rng.random() > 0.5 else rng.choice([i for i in ids if any(s.id in v for v in PRIMARY.values())] or ids)
            direction = -1 if rng.random() < 0.18 else 1
            m = lib[mech]
            kw = _kw(m, rng)
            text = (f"This {PERSONA[s.category]} study examines {kw}. We find that {kw} {rng.choice(DOWN if direction < 0 else UP)}. "
                    f"{rng.choice(m['channels']).capitalize()}. See Figure 1 and Table 2.")
            pub = today - dt.timedelta(days=rng.randint(1, lookback_days))
            docs.append(research.Document(s.id, f"[SYNTHETIC] {m['label']}: evidence {k + 1}",
                                          f"https://example.invalid/{s.id}/{mech}/{k}", pub.isoformat(), text))
    for d in sorted(docs, key=lambda x: x.published):  # chronological, as ingestion would see them
        r = research.ingest_document(db, d, lib, now=dt.datetime.combine(dt.date.fromisoformat(d.published), dt.time(12), tzinfo=dt.timezone.utc))
        if r:
            out["docs"] += 1
            out["alerts"] += len(r["alerts"])
    for s in SOURCES:
        db.execute("INSERT INTO ingest_log(source,ts,ok,n_rows,error) VALUES(?,?,?,?,?)", (f"research:{s.id}", dt.datetime.combine(today, dt.time(6), tzinfo=dt.timezone.utc).isoformat(), 1, per_source, None))
    db.commit()
    return out
