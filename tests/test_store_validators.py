import sqlite3

import pytest

from biasfeed.store import GENESIS, ReportStore
from biasfeed.validators import validate_report


def report(version=1, start="2026-09-22T18:00:00-04:00", **kw):
    r = {"instrument": "NQ", "horizon": "overnight", "version": version, "window": {"start": start},
         "bias": "bearish", "conviction": {"label": "low"}, "evidence_cutoff": "2026-09-22T17:30:00-04:00",
         "prepared_at": "2026-09-22T17:50:00-04:00", "disclaimer": "Educational macro analysis; not investment advice.",
         "main_idea": ("Bearish, with low conviction. Sticky services inflation and a firmer front end keep the ten year real yield "
                       "near 2.1 percent, a headwind for long duration equities; easing funding spreads and a firmer Asia tech tape "
                       "are real counterweights but unconfirmed by rates, so the call stays modest into the 08:30 data."),
         "why_this_window": "Data lands before the cash open and the curve has not repriced in either direction.",
         "key_reasons": [{"pillar": "rates", "text": "Ten year real yield at 2.1 percent.", "evidence_ids": ["e1"]}]}
    r.update(kw)
    return r


PACKET = {"numbers": [10], "evidence_items": [
    {"id": "e1", "source_ts": "2026-09-22T16:00:00-04:00", "numbers": [2.1]},
    {"id": "e2", "source_ts": "2026-09-22T12:00:00-04:00", "numbers": []}]}


def test_valid_report_passes():
    assert validate_report(report(), PACKET) == []


@pytest.mark.parametrize(
    "mut,rule",
    [({"main_idea": "Bullish setup " + "word " * 60}, "direction_word"),
     ({"main_idea": report()["main_idea"].replace("2.1", "9.9")}, "numeric_mismatch"),
     ({"why_this_window": "Take a stop loss near the lows."}, "banned"),
     ({"main_idea": "Too short."}, "length"),
     ({"disclaimer": ""}, "disclaimer"),
     ({"key_reasons": [{"pillar": "rates", "text": "x", "evidence_ids": ["nope"]}]}, "grounding")],
)
def test_validator_catches(mut, rule):
    assert rule in {f.rule for f in validate_report(report(**mut), PACKET)}


def test_cutoff_and_freshness():
    late = {"evidence_items": [{"id": "e1", "source_ts": "2026-09-22T18:00:00-04:00", "numbers": [2.1]}]}
    rules = {f.rule for f in validate_report(report(), late)}
    assert {"cutoff", "freshness"} <= rules


def test_counter_case_phrase_allowed_under_bearish_call():
    r = report(main_idea=report()["main_idea"].replace("Bearish, with low conviction.", "Bearish, with low conviction. The bullish case loses here."))
    assert "direction_word" not in {f.rule for f in validate_report(r, PACKET)}


def test_store_chain_idempotent_and_immutable():
    s = ReportStore()
    h1, new1 = s.publish(report(1), "t1")
    h1b, new1b = s.publish(report(1), "t1")  # duplicate key is a no-op
    assert new1 and not new1b and h1 == h1b
    h2, _ = s.publish(report(2), "t2")
    assert s.get("NQ", "overnight", "2026-09-22T18:00:00-04:00", 2)["prev_hash"] == h1 != GENESIS
    assert s.verify_chain() and s.head() == h2
    with pytest.raises(sqlite3.DatabaseError):
        s.db.execute("UPDATE report SET content_json='{}'")
    with pytest.raises(sqlite3.DatabaseError):
        s.db.execute("DELETE FROM report")


def test_tamper_detected():
    s = ReportStore()
    s.publish(report(1), "t1")
    s.publish(report(2), "t2")
    s.db.execute("DROP TRIGGER report_no_update")
    s.db.execute("UPDATE report SET content_json=replace(content_json,'bearish','bullish') WHERE seq=1")
    assert not s.verify_chain()
