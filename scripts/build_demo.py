"""Build the SYNTHETIC demo: web/demo_data.json and the self-contained web/demo.html (data inlined).
usage: python scripts/build_demo.py"""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from biasfeed.export import build_payload  # noqa: E402
from biasfeed.pipeline import Pipeline  # noqa: E402
from biasfeed.synth import SynthWorld  # noqa: E402

HZ = ("overnight", "rth", "daily", "weekly")
NOW = dt.datetime(2026, 9, 29, 1, 39)  # demo clock (ET): overnight session active


def main() -> None:
    w = SynthWorld(start=dt.date(2026, 1, 5), end=dt.date(2026, 10, 30), seed=11)
    p = Pipeline(w)
    last = dt.date(2026, 9, 29)
    p.run_period(dt.date(2026, 2, 2), last)
    now = NOW.replace(tzinfo=__import__("biasfeed.cmecal", fromlist=["NY"]).NY)
    p.grade_due(now)
    data = build_payload(p.store, p.led, now, recent_days=14, meta={"demo_now": NOW.isoformat(), "generated_for": "layout reference",
                                                                  "engine": w.cfg["engine_version"], "n_reports": p.stats["published"]})
    web = ROOT / "web"
    blob = json.dumps(data, separators=(",", ":"), default=str)
    (web / "demo_data.json").write_text(blob)
    tpl = (web / "index.html").read_text()
    (web / "demo.html").write_text(tpl.replace("/*DATA*/null", blob))
    print(f"reports embedded={len(data['reports'])} json={len(blob) // 1024}KB held={p.stats['held']}")


if __name__ == "__main__":
    main()
