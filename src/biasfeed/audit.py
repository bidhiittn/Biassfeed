"""Weekly self-audit across all 29 pipelines: broken scrapers, missed drops, category balance (spec s6)."""
from __future__ import annotations

import datetime as dt
import sqlite3

from .research import ensure_schema
from .sources import CATEGORIES, SOURCES


def weekly_audit(db: sqlite3.Connection, now: dt.datetime, window_days: int = 90) -> dict:
    ensure_schema(db)
    since = (now - dt.timedelta(days=window_days)).date().isoformat()
    per_source, missed, never, broken = {}, [], [], []
    for s in SOURCES:
        last_pub = db.execute("SELECT MAX(published) FROM research_doc WHERE source_id=?", (s.id,)).fetchone()[0]
        n = db.execute("SELECT COUNT(*) FROM research_doc WHERE source_id=? AND published>=?", (s.id, since)).fetchone()[0]
        runs = db.execute("SELECT ok FROM ingest_log WHERE source=? ORDER BY id DESC LIMIT 3", (f"research:{s.id}",)).fetchall()
        ok_ever = db.execute("SELECT 1 FROM ingest_log WHERE source=? AND ok=1 LIMIT 1", (f"research:{s.id}",)).fetchone() is not None
        is_broken = len(runs) == 3 and all(r[0] == 0 for r in runs)
        age = (now.date() - dt.date.fromisoformat(last_pub)).days if last_pub else None
        is_missed = age is not None and age > max(3 * s.cadence_days, 14)
        per_source[s.id] = {"name": s.name, "category": s.category, "docs": n, "last_published": last_pub, "age_days": age,
                            "ingest_ok_ever": ok_ever, "broken": is_broken, "missed_drops": is_missed}
        (broken if is_broken else missed if is_missed else never if (n == 0 and not ok_ever) else []).append(s.id)
    cat_counts = {c: sum(v["docs"] for v in per_source.values() if v["category"] == c) for c in CATEGORIES}
    total = sum(cat_counts.values())
    imbalance = [c for c, v in cat_counts.items() if total >= 20 and v / total < 0.10]
    covered = all(v["docs"] > 0 or v["ingest_ok_ever"] for v in per_source.values())
    return {"asof": now.isoformat(), "sources": 29, "all_sources_covered": covered and not broken, "broken": broken, "missed_drops": missed,
            "never_ingested": [i for i, v in per_source.items() if v["docs"] == 0 and not v["ingest_ok_ever"]],
            "category_counts": cat_counts, "category_imbalance": imbalance, "per_source": per_source}
