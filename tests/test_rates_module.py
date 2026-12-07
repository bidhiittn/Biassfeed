import datetime as dt

import pytest

from biasfeed import rates_module as R


def test_reference_check_73bp_2_93_hikes():
    s = R.path_summary(3.882, [(dt.date(2026, 12, 9), 3.95), (dt.date(2027, 6, 16), 4.614)])
    assert s["total_bp"] == pytest.approx(73.2, abs=1e-6)
    assert s["hikes"] == pytest.approx(2.928, abs=1e-6)
    assert round(s["hikes"], 2) == 2.93 and s["terminal_date"] == dt.date(2027, 6, 16)
    assert R.hikes_priced(4.614, 3.882) == pytest.approx(2.928)


def test_cuts_are_negative():
    assert R.hikes_priced(3.382, 3.882) == pytest.approx(-2.0)


def test_curve_shape():
    c = R.curve_shape(4.0, 4.4, 4.9)
    assert c["s2s10_bp"] == pytest.approx(40) and c["s10s30_bp"] == pytest.approx(50)


def test_synchronized():
    assert R.synchronized({"FED": 0.8, "ECB": 0.6, "BOE": 1.0})
    assert not R.synchronized({"FED": 0.8, "ECB": 0.3})
    assert not R.synchronized({"FED": 0.8, "ECB": -0.8})
    assert R.synchronized({"FED": -0.8, "ECB": -0.6})
    assert not R.synchronized({"FED": 0.8, "ECB": None})  # one datum is not synchronization


def test_repricing_z_uses_changes_and_needs_history():
    assert R.repricing_driver_z([1.0] * 5, 10.0) == 0.0
    hist = [(-1) ** i * (1 + i % 3) for i in range(40)]
    assert R.repricing_driver_z(hist, 30.0) == 3.0
    assert R.repricing_driver_z(hist, 0.0) == pytest.approx(0.0, abs=0.7)
