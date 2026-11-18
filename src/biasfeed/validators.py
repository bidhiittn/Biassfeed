"""Report validators (file 06 s4). All must pass; failures regenerate, then fall back to deterministic text."""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass

DISCLAIMER_MARKER = "not investment advice"
BANNED = [
    r"\bstop[- ]?loss\b", r"\bprice target\b", r"\bentry (?:at|price|zone)\b", r"\bgo (?:long|short)\b",
    r"\b(?:buy|sell) (?:now|at|the dip|here)\b", r"\bguarantee[sd]?\b", r"\brisk[- ]free (?:profit|trade)\b",
    r"\bcan'?t lose\b", r"\bposition siz", r"\bto the moon\b",
]
OPPOSITE = {"bullish": r"\bbearish\b", "bearish": r"\bbullish\b"}
MONTHS = "Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec"
LIMITS = {"main_idea": (45, 90), "key_reason": (0, 28), "why_this_window": (0, 60)}


@dataclass(frozen=True)
class Failure:
    rule: str
    detail: str


def _words(s: str) -> int:
    return len(s.split())


ENTITIES = ("S&P 500", "Nasdaq 100", "Russell 2000", "Nasdaq-100")


def _numbers(text: str) -> list[float]:
    t = text
    for e in ENTITIES:
        t = t.replace(e, " ")
    t = re.sub(r"\b\d{1,2}:\d{2}\b", " ", t)
    t = re.sub(rf"\b(?:{MONTHS})[a-z]*\.? \d{{1,2}}(?:, \d{{4}})?", " ", t)
    t = re.sub(r"\b(?:19|20)\d{2}\b", " ", t)
    return [float(x) for x in re.findall(r"(?<![\w.])-?\d+(?:\.\d+)?", t)]


def validate_report(report: dict, packet: dict, now: dt.datetime | None = None) -> list[Failure]:
    fails: list[Failure] = []
    cutoff = dt.datetime.fromisoformat(report["evidence_cutoff"])
    items = {e["id"]: e for e in packet["evidence_items"]}

    texts = [("main_idea", report["main_idea"]), ("why_this_window", report["why_this_window"])]
    texts += [(f"key_reason[{i}]", r["text"]) for i, r in enumerate(report["key_reasons"])]

    for r in report["key_reasons"]:  # grounding
        ids = r.get("evidence_ids") or []
        if not ids or any(i not in items for i in ids):
            fails.append(Failure("grounding", f"unknown or missing evidence ids in: {r['text'][:40]}"))
    allowed = [float(v) for e in items.values() for v in e.get("numbers", [])]
    allowed += [float(v) for v in packet.get("numbers", [])]
    for name, text in texts:  # numeric match
        for n in _numbers(text):
            if not any(abs(n - a) <= max(1e-9, 0.005 * abs(a)) for a in allowed):
                fails.append(Failure("numeric_mismatch", f"{name}: {n} not in packet"))

    for e in items.values():  # cutoff
        if dt.datetime.fromisoformat(e["source_ts"]) > cutoff:
            fails.append(Failure("cutoff", f"{e['id']} after evidence cutoff"))

    bias = report["bias"]  # consistency
    if bias in OPPOSITE:
        for name, text in texts:
            scrubbed = re.sub(rf"\b{'bullish' if bias == 'bearish' else 'bearish'} case\b", "", text, flags=re.IGNORECASE)
            if re.search(OPPOSITE[bias], scrubbed, flags=re.IGNORECASE):
                fails.append(Failure("direction_word", f"{name} contradicts {bias} call"))
    label = report["conviction"]["label"]
    if label == "low" and re.search(r"\b(?:high conviction|strongly|decisive)\b", report["main_idea"], re.IGNORECASE):
        fails.append(Failure("hedging", "low conviction label with strong language"))

    for name, text in texts:  # banned
        for pat in BANNED:
            if re.search(pat, text, re.IGNORECASE):
                fails.append(Failure("banned", f"{name}: /{pat}/"))

    lo, hi = LIMITS["main_idea"]
    if not lo <= _words(report["main_idea"]) <= hi:
        fails.append(Failure("length", f"main_idea words={_words(report['main_idea'])}"))
    for i, r in enumerate(report["key_reasons"]):
        if _words(r["text"]) > LIMITS["key_reason"][1]:
            fails.append(Failure("length", f"key_reason[{i}] too long"))
    if _words(report["why_this_window"]) > LIMITS["why_this_window"][1]:
        fails.append(Failure("length", "why_this_window too long"))

    horizon_days = 7 if report["horizon"] == "weekly" else 1  # freshness
    prepared = dt.datetime.fromisoformat(report["prepared_at"])
    fresh = [e for e in items.values() if prepared - dt.datetime.fromisoformat(e["source_ts"]) <= dt.timedelta(days=horizon_days)]
    if len(fresh) < 2:
        fails.append(Failure("freshness", f"{len(fresh)} fresh evidence items (<2)"))

    if packet.get("doctrine"):  # never copy retrieved book text: paraphrase only
        from .kb import verbatim_overlap
        chunks = [c["text"] for c in packet["doctrine"]]
        for name, text in texts:
            if verbatim_overlap(text, chunks):
                fails.append(Failure("copied_doctrine", name))
    if DISCLAIMER_MARKER not in report.get("disclaimer", "").lower():
        fails.append(Failure("disclaimer", "missing"))
    return fails
