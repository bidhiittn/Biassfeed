import datetime as dt

import pytest

from biasfeed.scorecard import Scorecard, grade_return

T0 = dt.datetime(2026, 1, 12, 14, tzinfo=dt.UTC)
T1 = T0 + dt.timedelta(hours=7)


def _rec(sc, direction="bullish", p=0.6, modules=("rates",), **kw):
    return sc.record("ES", "rth", direction, p, "close below 5000", 0.002, ["CPI"], {"x": 1}, list(modules),
                     T0, T1, 5000.0, **kw)


def test_grade_return_rules():
    assert grade_return("bullish", 0.01, 0.002) == "hit"
    assert grade_return("bullish", -0.01, 0.002) == "miss"
    assert grade_return("bullish", 0.001, 0.002) == "flat"
    assert grade_return("bearish", -0.01, 0.002) == "hit"
    assert grade_return("neutral", 0.001, 0.002) == "hit"
    assert grade_return("neutral", 0.005, 0.002) == "flat"
    assert grade_return("neutral", 0.009, 0.002) == "miss"      # > 4 * band


def test_record_validation():
    sc = Scorecard()
    with pytest.raises(ValueError):
        sc.record("ES", "rth", "up", 0.6, "x", 0.002, [], {}, [], T0, T1, 5000.0)
    with pytest.raises(ValueError):
        sc.record("ES", "rth", "bullish", 1.4, "x", 0.002, [], {}, [], T0, T1, 5000.0)
    with pytest.raises(ValueError):
        sc.record("ES", "rth", "bullish", 0.6, "  ", 0.002, [], {}, [], T0, T1, 5000.0)
    with pytest.raises(ValueError):
        sc.record("ES", "rth", "bullish", 0.6, "x", 0.002, [], {}, [], T1, T0, 5000.0)


def test_grade_due_brier_mfe_mae_invalidation():
    sc = Scorecard()
    i = _rec(sc, invalidation_level=4990.0, invalidation_side="below")
    assert sc.grade_due(T0, {i: [5000, 5100]}) == []                  # not yet due
    assert sc.grade_due(T1, {}) == []                                 # no path: stays open
    assert sc.grade_due(T1, {i: [5000, 4985, 5050, 5100]}) == [i]
    r = sc.db.execute("SELECT * FROM thesis WHERE id=?", (i,)).fetchone()
    assert r["grade"] == "hit" and r["invalidated"] == 1
    assert r["brier"] == pytest.approx(0.16)
    assert r["mfe"] == pytest.approx(0.02) and r["mae"] == pytest.approx(-0.003)
    assert sc.grade_due(T1, {i: [5000, 1]}) == []                     # graded once only


def test_hit_rates_by_horizon_and_module():
    sc = Scorecard()
    a = _rec(sc, modules=("rates", "oil"))
    b = _rec(sc, direction="bearish", modules=("rates",))
    sc.grade_due(T1, {a: [5000, 5100], b: [5000, 5100]})
    assert sc.hit_rates()["rth"] == {"n": 2, "hits": 1, "hit_rate": 0.5}
    m = sc.hit_rates("module")
    assert m["rates"]["n"] == 2 and m["oil"]["hit_rate"] == 1.0


def test_module_weights_neutral_until_30_then_clipped():
    sc = Scorecard()
    ids = [_rec(sc, p=0.9, modules=("good",)) for _ in range(29)]
    sc.grade_due(T1, {i: [5000, 5100] for i in ids})
    assert sc.module_weights()["good"] == 1.0
    j = _rec(sc, p=0.9, modules=("good",))
    sc.grade_due(T1, {j: [5000, 5100]})
    assert sc.module_weights()["good"] == 1.5
    sc2 = Scorecard()
    ids = [_rec(sc2, p=0.99, modules=("bad",)) for _ in range(30)]
    sc2.grade_due(T1, {i: [5000, 4900] for i in ids})
    assert sc2.module_weights()["bad"] == 0.3


def test_recap_claim_needs_prior_call():
    sc = Scorecard()
    ok, why = sc.validate_recap_claim("CPI came in as expected.", "ES", "rth", T1)
    assert not ok and "no stored prior call" in why
    _rec(sc)
    assert sc.validate_recap_claim("CPI came in as expected.", "ES", "rth", T1)[0]
    assert not sc.validate_recap_claim("CPI came in as expected.", "ES", "rth", T0)[0]   # call not yet made
    assert sc.validate_recap_claim("Yields rose.", "NQ", "rth", T1)[0]
