"""Build the SYNTHETIC demo: web/demo_data.json and the self-contained web/demo.html (data inlined).
usage: python scripts/build_demo.py"""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from biasfeed import evaluation as EV  # noqa: E402
from biasfeed.pipeline import Pipeline  # noqa: E402
from biasfeed.synth import INSTR, SynthWorld  # noqa: E402

HZ = ("overnight", "rth", "daily", "weekly")
NOW = dt.datetime(2026, 9, 29, 1, 39)  # demo clock (ET): overnight session active


def compact(r: dict, out: dict | None) -> dict:
    return {"i": r["instrument"], "h": r["horizon"], "d": r["trade_date"], "v": r["version"], "b": r["bias"],
            "l": r["conviction"]["label"], "s": r["conviction"]["score"], "p": r["conviction"]["p_correct"],
            "n": r["conviction"]["bucket_n"], "m": r["main_idea"], "r": [[k["pillar"], k["text"]] for k in r["key_reasons"]],
            "o": r.get("counter_text", []), "w": r["why_this_window"], "x": r["invalidation"],
            "e": [[e["name"], e["ts"], e["importance"], e["consensus"]] for e in r["events"]], "g": r["change_since_prior"],
            "dc": r["considered_and_discounted"], "ws": r["window"]["start"], "we": r["window"]["end"], "cut": r["evidence_cutoff"],
            "prep": r["prepared_at"], "c": r["contract"], "mv": r["model"]["engine"], "hs": r["hash"][:10], "cap": r["caps_applied"],
            "dh": r["model"]["data_health"], "out": out}


def main() -> None:
    w = SynthWorld(start=dt.date(2026, 1, 5), end=dt.date(2026, 10, 30), seed=11)
    p = Pipeline(w)
    last = dt.date(2026, 9, 29)
    p.run_period(dt.date(2026, 2, 2), last)
    now = NOW.replace(tzinfo=__import__("biasfeed.cmecal", fromlist=["NY"]).NY)
    p.grade_due(now)
    final = {(r["instrument"], r["horizon"], r["window_start"]): r for r in p.led.final_rows()}
    recent_from = dt.date(2026, 9, 15).isoformat()
    reports, dates = [], {}
    for (content,) in p.store.db.execute("SELECT content_json FROM report ORDER BY seq"):
        r = json.loads(content)
        dates.setdefault(f"{r['instrument']}|{r['horizon']}", {})[r["trade_date"]] = r["bias"]
        if dt.datetime.fromisoformat(r["prepared_at"]) > now:
            continue  # not yet published at the demo clock
        if r["trade_date"] >= recent_from:
            g = final.get((r["instrument"], r["horizon"], r["window"]["start"]))
            out = {"g": g["grade"], "ret": g["ret"], "imp": g["implied"]} if g and g["version"] == r["version"] else None
            reports.append(compact(r, out))
    rows = p.led.final_rows()
    track, recent = {}, {}
    for inst in (*INSTR, None):
        t = EV.track_record(rows, inst)
        t["calibration"] = EV.calibration_metrics([x for x in rows if inst is None or x["instrument"] == inst])
        track[inst or "ALL"] = t
        rs = [x for x in rows if inst is None or x["instrument"] == inst][-30:]
        recent[inst or "ALL"] = [[x["trade_date"], x["horizon"], x["direction"], x["label"], x["grade"], x["ret"]] for x in reversed(rs)]
    data = {"meta": {"synthetic": True, "demo_now": NOW.isoformat(), "generated_for": "layout reference", "engine": w.cfg["engine_version"],
                     "n_reports": p.stats["published"]}, "reports": reports, "dates": dates, "track": track, "recent": recent}
    web = ROOT / "web"
    blob = json.dumps(data, separators=(",", ":"), default=str)
    (web / "demo_data.json").write_text(blob)
    tpl = (web / "index.html").read_text()
    (web / "demo.html").write_text(tpl.replace("/*DATA*/null", blob))
    print(f"reports embedded={len(reports)} json={len(blob) // 1024}KB held={p.stats['held']}")


if __name__ == "__main__":
    main()
