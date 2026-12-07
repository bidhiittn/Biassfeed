import datetime as dt

import pytest

from biasfeed import crossasset as X
from biasfeed import engine as E

CUT = dt.datetime(2026, 1, 14, 12, tzinfo=dt.UTC)


def test_rebase():
    assert X.rebase([5000, 5050], 5000) == [100.0, 101.0]


def test_confirmation_scores():
    up = {"NQ": 0.5, "RTY": 0.4, "DXY": -0.3, "EURUSD": 0.2}
    assert X.confirmation("ES", "bullish", up) == 1.0
    assert X.confirmation("ES", "bearish", up) == -1.0
    mixed = {"NQ": 0.5, "RTY": -0.4, "DXY": -0.3, "EURUSD": -0.2}
    assert X.confirmation("ES", "bullish", mixed) == 0.0
    assert X.confirmation("ES", "neutral", up) is None
    assert X.confirmation("ES", "bullish", {}) is None  # missing is not zero


def test_flat_moves_dilute_and_missing_excluded():
    m = {"NQ": 0.5, "RTY": 0.01, "DXY": 0.0}  # RTY, DXY flat; EURUSD missing
    assert X.confirmation("ES", "bullish", m) == pytest.approx(1 / 3)


def test_multiplier_range():
    assert X.conviction_multiplier(-1) == pytest.approx(0.8)
    assert X.conviction_multiplier(1) == pytest.approx(1.0)
    assert X.conviction_multiplier(None) == 1.0


def _fv(**kw):
    return E.FeatureVector("NQ", "daily", CUT, (E.DriverInput("real_yield", -1.0, CUT),
                                                E.DriverInput("liquidity", 1.0, CUT)), **kw)


def test_confirmation_and_crowding_multiply_conviction_not_direction():
    base = E.run_engine(_fv())
    assert base.direction == "bullish"
    div = E.run_engine(_fv(confirmation=0.8))
    crowd = E.run_engine(_fv(crowding=0.8))
    assert div.direction == crowd.direction == base.direction and div.composite == base.composite
    assert div.conviction_score == pytest.approx(base.conviction_score * 0.8)
    assert crowd.conviction_score == pytest.approx(base.conviction_score * 0.8)
    assert "cross_asset_divergence" in div.caps_applied and "crowded_positioning" in crowd.caps_applied
    assert div.inputs_hash != base.inputs_hash != crowd.inputs_hash


def test_defaults_leave_legacy_hash_and_caps_untouched():
    r = E.run_engine(_fv())
    assert not {"cross_asset_divergence", "crowded_positioning"} & set(r.caps_applied)
