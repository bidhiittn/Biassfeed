"""Client payload (same shape for the live API bootstrap and the static demo): reports, calendar dots, track record, registry."""
from __future__ import annotations

import datetime as dt
import json

from . import evaluation as EV
from .instruments import payload_registry
from .ledger import Ledger
from .store import ReportStore

INSTR = ("ES", "NQ", "RTY", "GC")


def compact(r: dict, out: dict | None) -> dict:
    return {"i": r["instrument"], "h": r["horizon"], "d": r["trade_date"], "v": r["version"], "b": r["bias"],
            "l": r["conviction"]["label"], "s": r["conviction"]["score"], "p": r["conviction"]["p_correct"],
            "n": r["conviction"]["bucket_n"], "m": r["main_idea"], "r": [[k["pillar"], k["text"]] for k in r["key_reasons"]],
            "o": r.get("counter_text", []), "w": r["why_this_window"], "x": r["invalidation"],
            "e": [[e["name"], e["ts"], e["importance"], e["consensus"]] for e in r["events"]], "g": r["change_since_prior"],
            "dc": r["considered_and_discounted"], "ws": r["window"]["start"], "we": r["window"]["end"], "cut": r["evidence_cutoff"],
            "prep": r["prepared_at"], "c": r["contract"], "mv": r["model"]["engine"], "hs": r["hash"][:10], "cap": r["caps_applied"],
            "dh": r["model"]["data_health"], "hc": r.get("history_context"), "dr": r.get("doctrine_refs", []), "out": out,
            "ph": r.get("primary_horizon"), "sv": r.get("secondary_views", []), "ct": r.get("catalysts", []),
            "wm": r.get("what_would_change_my_mind", []), "ap": r.get("already_priced"), "db": r.get("driver_breakdown", [])}


ASSET_NAMES = {"rates": "US Treasuries", "fx": "US Dollar", "equities": "US Equities", "credit": "Credit", "commodities": "Gold & Commodities", "vol_liq": "Volatility & Liquidity"}


def research_block(rdb, now: dt.datetime) -> dict:
    from .asset_report import build_asset_report, validate_asset_report
    from .audit import weekly_audit
    from .sources import SOURCES
    reps = {}
    for ac, name in ASSET_NAMES.items():
        r = build_asset_report(rdb, ac, name, now.date())
        r["validation"] = validate_asset_report(r, rdb)
        reps[ac] = r
    a = weekly_audit(rdb, now)
    a.pop("per_source")
    return {"reports": reps, "audit": a, "sources": [[s.id, s.name, s.category] for s in SOURCES]}


def build_payload(store: ReportStore, led: Ledger, now: dt.datetime, recent_days: int = 14, meta: dict | None = None, research_db=None) -> dict:
    final = {(r["instrument"], r["horizon"], r["window_start"]): r for r in led.final_rows()}
    since = (now.date() - dt.timedelta(days=recent_days)).isoformat()
    reports, dates = [], {}
    for (content,) in store.db.execute("SELECT content_json FROM report ORDER BY seq"):
        r = json.loads(content)
        if dt.datetime.fromisoformat(r["prepared_at"]) > now:
            continue  # not yet published at `now`
        dates.setdefault(f"{r['instrument']}|{r['horizon']}", {})[r["trade_date"]] = r["bias"]
        if r["trade_date"] >= since:
            g = final.get((r["instrument"], r["horizon"], r["window"]["start"]))
            out = {"g": g["grade"], "ret": g["ret"], "imp": g["implied"]} if g and g["version"] == r["version"] else None
            reports.append(compact(r, out))
    rows = led.final_rows()
    track, recent = {}, {}
    for inst in (*INSTR, None):
        sel = [x for x in rows if inst is None or x["instrument"] == inst]
        t = EV.track_record(sel)
        t["calibration"] = EV.calibration_metrics(sel)
        track[inst or "ALL"] = t
        recent[inst or "ALL"] = [[x["trade_date"], x["horizon"], x["direction"], x["label"], x["grade"], x["ret"]] for x in reversed(sel[-30:])]
    return {"meta": {"synthetic": True, **(meta or {})}, "reports": reports, "dates": dates, "track": track, "recent": recent,
            "registry": payload_registry(), "research": research_block(research_db, now) if research_db is not None else None}
