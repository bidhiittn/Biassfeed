import datetime as dt

import pytest

from biasfeed.eventledger import EventLedger

T0 = dt.datetime(2026, 1, 14, 13, 30, tzinfo=dt.UTC)


def _ledger():
    L = EventLedger()
    L.add_event("cpi1", "CPI", "data", T0, 3, consensus=0.3, prior=0.2, instruments=("ES", "NQ"))
    return L


def test_pre_bias_frozen_and_before_event():
    L = _ledger()
    with pytest.raises(ValueError):
        L.set_pre_bias("cpi1", {"ES": "bullish"}, T0)  # not strictly before
    L.set_pre_bias("cpi1", {"ES": "bullish"}, T0 - dt.timedelta(hours=1))
    with pytest.raises(ValueError):
        L.set_pre_bias("cpi1", {"ES": "bearish"}, T0 - dt.timedelta(minutes=5))
    assert L.get("cpi1")["pre_bias_json"] == {"ES": "bullish"}


def test_surprise_z_clipped():
    L = _ledger()
    assert L.record_actual("cpi1", 0.4, 0.1) == pytest.approx(1.0)
    assert L.record_actual("cpi1", 5.0, 0.1) == 5.0
    assert L.record_actual("cpi1", -5.0, 0.1) == -5.0


def test_verdict_requires_prebias_and_grades():
    L = _ledger()
    with pytest.raises(ValueError):
        L.post_verdict("cpi1", {"ES": 1.0}, {"ES": 0.2})
    L.set_pre_bias("cpi1", {"ES": "bullish", "NQ": "bearish", "RTY": "neutral"}, T0 - dt.timedelta(hours=2))
    v = L.post_verdict("cpi1", {"ES": 0.5, "NQ": 0.1, "RTY": 0.1}, {"ES": 0.2, "NQ": 0.2, "RTY": 0.2})
    assert v == {"ES": "right", "NQ": "flat", "RTY": "right"}
    v2 = L.post_verdict("cpi1", {"ES": -0.5, "NQ": 0.5}, {"ES": 0.2, "NQ": 0.2})
    assert v2 == {"ES": "wrong", "NQ": "wrong"}  # missing RTY not zero-filled


def test_next_catalysts_after_cutoff_max_three():
    L = _ledger()
    for i in range(5):
        L.add_event(f"e{i}", f"E{i}", "other", T0 + dt.timedelta(days=i + 1), 1 + i % 3)
    got = L.next_catalysts(T0 - dt.timedelta(days=1), n=10)
    assert len(got) == 3 and got[0]["event_id"] == "cpi1"
    assert all(g["ts"] > (T0 - dt.timedelta(days=1)).isoformat() for g in got)
    assert [g["event_id"] for g in L.next_catalysts(T0)] == ["e0", "e1", "e2"]


def test_naive_datetime_rejected():
    L = EventLedger()
    with pytest.raises(ValueError):
        L.add_event("x", "x", "data", dt.datetime(2026, 1, 1), 1)
