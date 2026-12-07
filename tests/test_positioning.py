import pytest

from biasfeed import positioning as P


def test_levered_flow_signs_and_magnitudes():
    assert P.levered_etf_flow(10.0, 3, -0.05) == pytest.approx(-3.0)   # bull 3x, down day: selling
    assert P.levered_etf_flow(10.0, -1, -0.05) == pytest.approx(-1.0)  # inverse also sells on down day
    assert P.levered_etf_flow(10.0, 3, 0.05) > 0
    assert P.levered_etf_flow(10.0, 1, -0.05) == 0.0                   # unlevered: no rebalancing


def test_vix_rank():
    assert P.vix_spike_rank(120.0) == (1, 10)
    assert P.vix_spike_rank(30.0) == (10, 10)
    assert P.vix_spike_rank(65.0)[0] == 3  # above 64.9 only by 115.6 and 74.0


def test_washout_score_bands_and_clip():
    assert P.washout_score(-8, -50, 60, 50) == 2.0                      # 3.0 raw, clipped
    assert P.washout_score(-5.5, -25, 35, 50) == pytest.approx(1.5)
    assert P.washout_score(-1, 25, -25, 95) == pytest.approx(-1.75)
    assert P.washout_score(-3, 0, 0, 50) == 0.0
    assert P.washout_score(-3, 0, 0, 10) == 0.25


def test_contrarian_all_three_and_expiry():
    assert P.contrarian_long(-7, -40, 50)
    assert not P.contrarian_long(-6.9, -40, 50)
    assert not P.contrarian_long(-7, -39, 50)
    assert not P.contrarian_long(-7, -40, 49)
    assert P.contrarian_long(-7, -40, 50, sessions_since_signal=9)
    assert not P.contrarian_long(-7, -40, 50, sessions_since_signal=10)


def test_cot_dampener_and_driver_z():
    assert P.cot_dampener(90) == 0.8 and P.cot_dampener(10) == 0.8 and P.cot_dampener(50) == 1.0
    assert P.washout_driver_z(2.0) == 3.0 and P.washout_driver_z(-1.0) == -1.5
