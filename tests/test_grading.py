import math

import pytest

from biasfeed import grading as G


def test_return_and_implied_move():
    assert G.window_return(100, 101) == pytest.approx(math.log(1.01))
    assert G.implied_move(16.0) == pytest.approx(0.16 / math.sqrt(252))
    assert G.implied_move(16.0, 0.3) == pytest.approx(0.16 / math.sqrt(252) * math.sqrt(0.3))
    with pytest.raises(ValueError):
        G.window_return(0, 1)


M = 0.01  # implied 1-sigma; band = 0.0025
@pytest.mark.parametrize(
    "call,ret,expected",
    [("bullish", 0.003, "hit"), ("bullish", -0.003, "miss"), ("bullish", 0.002, "flat"), ("bullish", 0.0025, "flat"),
     ("bearish", -0.003, "hit"), ("bearish", 0.003, "miss"), ("bearish", -0.001, "flat"),
     ("neutral", 0.002, "hit"), ("neutral", 0.0025, "hit"), ("neutral", 0.011, "miss"), ("neutral", 0.005, "flat")],
)
def test_grade(call, ret, expected):
    assert G.grade(call, ret, M) == expected


def test_bullish_bearish_mirror():
    for r in (-0.02, -0.003, 0.0, 0.001, 0.004, 0.03):
        a, b = G.grade("bullish", r, M), G.grade("bearish", -r, M)
        assert a == b


def test_excursions():
    assert G.excursions("neutral", 100, [101]) is None
    mfe, mae = G.excursions("bullish", 100, [99, 102, 101])
    assert mfe == pytest.approx(math.log(1.02)) and mae == pytest.approx(math.log(0.99))
    mfe, mae = G.excursions("bearish", 100, [101, 98])
    assert mfe == pytest.approx(-math.log(0.98)) and mae == pytest.approx(-math.log(1.01))


def test_wilson_known_values():
    lo, hi = G.wilson(50, 100)
    assert (lo, hi) == pytest.approx((0.4038, 0.5962), abs=1e-3)
    assert G.wilson(0, 0) == (0.0, 1.0)
    lo, hi = G.wilson(10, 10)
    assert hi == pytest.approx(1.0) and lo == pytest.approx(0.7225, abs=1e-3)


def test_hit_rates_two_definitions():
    h = G.hit_rates(["hit"] * 6 + ["miss"] * 2 + ["flat"] * 2)
    assert h["sign_accuracy"] == 0.75 and h["strict"] == 0.6 and h["n"] == 10


def test_brier_ece_skill():
    assert G.brier([0.5, 0.5], [1, 0]) == 0.25
    assert G.brier([1.0, 0.0], [1, 0]) == 0.0
    probs = [0.7] * 10
    assert G.ece(probs, [1] * 7 + [0] * 3) == pytest.approx(0.0)
    assert G.ece(probs, [1] * 4 + [0] * 6) == pytest.approx(0.3)
    assert G.relative_skill(0.2, 0.25) == pytest.approx(0.2)
    assert G.log_loss([0.5], [1]) == pytest.approx(math.log(2))
