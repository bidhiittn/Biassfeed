import math

import pytest

from biasfeed import internals as I


def test_drawdown_reference():
    assert I.drawdown_pct(31225, 27989.82) == pytest.approx(-10.36, abs=0.005)


def test_ratio_divergence():
    flat = [1.0] * 61
    up = [1.0] * 60 + [1.10]
    assert I.ratio_divergence(flat, up) == "cheapening"    # price flat, EPS ratio +10%
    assert I.ratio_divergence(up, flat) == "richening"
    assert I.ratio_divergence(flat, [1.0] * 60 + [1.01]) == "aligned"
    with pytest.raises(ValueError):
        I.ratio_divergence([1.0] * 5, [1.0] * 5)


def test_corr_break_sign_flip_and_jump():
    t = list(range(60))
    x = [math.sin(i / 3) for i in t]
    same = x[:30] + x[30:]
    y_flip = x[:30] + [-v for v in x[30:]]
    assert I.corr_break(x, y_flip)                          # +1 then -1
    assert not I.corr_break(x, same)
    y_noise = x[:30] + [math.sin(i / 3) * 0.9 + 0.1 * math.cos(i) for i in range(30, 60)]
    assert not I.corr_break(x, y_noise)
    with pytest.raises(ValueError):
        I.corr_break(x[:10], x[:10])


def test_constant_series_is_not_a_break():
    assert not I.corr_break([1.0] * 60, list(range(60)))


def test_driver_z():
    assert I.internals_driver_z("cheapening", False) == 0.5
    assert I.internals_driver_z("richening", True) == -1.5
    assert I.internals_driver_z("aligned", False) == 0.0
