"""Asset report schema (spec s5): header + bias meter, thesis (<=3 sentences), causal chain, evidence citation matrix, falsification.
Citations come only from stored documents; with no evidence the report says so and is NEUTRAL / CHOP at conviction 0."""
from __future__ import annotations

import datetime as dt
import re
import sqlite3

from .research import Signal, load_library, research_signal
from .sources import ASSET_CLASSES, BY_ID, RegimeMode

BIAS_LEVELS = ("STRONGLY BEARISH", "BEARISH", "NEUTRAL / CHOP", "BULLISH", "STRONGLY BULLISH")
HORIZON_LABEL = {"tactical": "Tactical: 1-3M", "cyclical": "Cyclical: 3-12M", "secular": "Secular: 1Y+"}


def bias_label(s: float, neutral: float = 0.15, strong: float = 0.5) -> str:
    return BIAS_LEVELS[4 if s >= strong else 3 if s >= neutral else 0 if s <= -strong else 1 if s <= -neutral else 2]


def build_asset_report(db: sqlite3.Connection, asset_class: str, asset_name: str, asof: dt.date, modes: RegimeMode | None = None,
                       lib: dict | None = None, max_cites: int = 8) -> dict:
    assert asset_class in ASSET_CLASSES
    lib = lib or load_library()
    sig: Signal = research_signal(db, asset_class, asof, modes, lib=lib)
    base = {"schema": "asset_report.v1", "asset": asset_name, "asset_class": asset_class, "asof": asof.isoformat(),
            "regime_modes": sorted((modes.active if modes else set()))}
    if not sig.contributions:
        return {**base, "directional_bias": "NEUTRAL / CHOP", "conviction": 0, "dominant_horizon": HORIZON_LABEL["cyclical"],
                "thesis": "No ingested research evidence is available for this asset class in the lookback window, so no directional view is expressed.",
                "causal_chain": [], "evidence": [], "falsification": [], "alerts": []}
    sign = 1 if sig.value >= 0 else -1
    top = sig.contributions[:3]
    docs = {r[0]: r for r in db.execute("SELECT doc_id, source_id, title, url, published FROM research_doc WHERE doc_id IN (%s)" % ",".join("?" * len(sig.contributions)),
                                         [c["doc_id"] for c in sig.contributions])}
    bias = bias_label(sig.value)
    lead = lib[top[0]["mech_id"]]["label"].lower()
    contra = [c for c in sig.contributions if c["contribution"] * sign < 0]
    if bias == "NEUTRAL / CHOP":
        n_all = len({c["source_id"] for c in sig.contributions})
        s1 = (f"{asset_name} shows offsetting research evidence from {n_all} source{'s' if n_all != 1 else ''} with no dominant direction; "
              f"the largest single mechanism is {lead}.")
    else:
        s1 = f"{asset_name} carries a {bias.lower()} research bias from {sig.n_sources} supporting source{'s' if sig.n_sources != 1 else ''} across {sig.n_categories} categor{'ies' if sig.n_categories != 1 else 'y'}, led by {lead}."
    s2 = "Transmission: " + "; ".join(lib[top[0]["mech_id"]]["channels"][:3]) + "."
    s3 = (f"The main opposing evidence is {lib[contra[0]['mech_id']]['label'].lower()} from {BY_ID[contra[0]['source_id']].name}." if contra
          else "No ingested source contradicts the lead mechanism in the window.")
    chain = []
    for c in top:
        m, d = lib[c["mech_id"]], docs[c["doc_id"]]
        chain.append({"catalyst": f"{m['label']} ({BY_ID[c['source_id']].name}: {d[2]})", "mechanism": " -> ".join(m["channels"]),
                      "repricing": f"{asset_class} price-bias {'+' if m['impacts'].get(asset_class, 0) * c['direction'] > 0 else '-'}"})
    evidence = []
    for c in sig.contributions[:max_cites]:
        d = docs[c["doc_id"]]
        evidence.append({"doc_id": d[0], "source_id": d[1], "source": BY_ID[d[1]].name, "title": d[2], "url": d[3], "published": d[4],
                         "mechanism": c["mech_id"], "weight": round(c["weight"], 4), "stance": "supports" if c["contribution"] * sign > 0 else "contradicts"})
    fals = []
    for c in top[:2]:
        fals += lib[c["mech_id"]]["falsify"]
    fals += [f"Contradicting mechanism strengthens: {lib[c['mech_id']]['label']}" for c in contra[:2]]
    alerts = [dict(zip(("ts", "kind", "mech_id", "doc_id"), r)) for r in db.execute(
        "SELECT ts,kind,mech_id,doc_id FROM research_alert ORDER BY id DESC LIMIT 5")]
    return {**base, "directional_bias": bias, "conviction": max(1, round(sig.conviction)), "dominant_horizon": HORIZON_LABEL[sig.dominant_horizon],
            "agreement": round(sig.agreement, 3), "thesis": " ".join((s1, s2, s3)), "causal_chain": chain, "evidence": evidence,
            "falsification": fals, "alerts": alerts}


def validate_asset_report(report: dict, db: sqlite3.Connection) -> list[str]:
    """Zero-hallucination checks: citations resolve to stored documents with identical metadata; thesis <= 3 sentences."""
    fails = []
    if report["directional_bias"] not in BIAS_LEVELS:
        fails.append("bad_bias")
    if not 0 <= report["conviction"] <= 100:
        fails.append("bad_conviction")
    if len([s for s in re.split(r"(?<=[.!?])\s+", report["thesis"].strip()) if s]) > 3:
        fails.append("thesis_too_long")
    for e in report["evidence"]:
        row = db.execute("SELECT source_id, title, url, published FROM research_doc WHERE doc_id=?", (e["doc_id"],)).fetchone()
        if row is None or (row[0], row[1], row[2], row[3]) != (e["source_id"], e["title"], e["url"], e["published"]):
            fails.append(f"unresolved_citation:{e['doc_id']}")
    if report["conviction"] > 0 and not report["evidence"]:
        fails.append("conviction_without_evidence")
    if report["conviction"] > 0 and not report["falsification"]:
        fails.append("missing_falsification")
    return fails
