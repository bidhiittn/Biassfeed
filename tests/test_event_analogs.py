import datetime as dt

import pytest

from biasfeed.event_analogs import event_grid


def _series(closes):
    d0 = dt.date(2020, 1, 1)
    return [d0 + dt.timedelta(days=i) for i in range(len(closes))], closes


def test_basic_stats_and_exclusion_of_incomplete_windows():
    dates, closes = _series([100, 101, 102, 103, 104, 105, 106, 107, 108, 109])
    g = event_grid(dates, closes, [dates[0], dates[7]], horizons=(1, 5))
    assert g[1]["n"] == 2
    assert g[5]["n"] == 1                       # second event lacks 5 forward sessions
    assert g[5]["mean"] == pytest.approx(0.05)
    assert g[5]["hit_rate"] == 1.0 and g[5]["worst_interim_drawdown"] == 0.0


def test_path_risk_warning_when_high_hit_rate_hides_drawdown():
    # 20 events; each: dip 12% then finish +2% -> hit rate 1.0, interim dd -12%
    closes, dates, events = [], [], []
    d = dt.date(2020, 1, 1)
    for _ in range(20):
        events.append(d)
        for px in (100, 88, 95, 102):
            closes.append(px)
            dates.append(d)
            d += dt.timedelta(days=1)
    g = event_grid(dates, closes, events, horizons=(3,))[3]
    assert g["n"] == 20 and g["hit_rate"] == 1.0
    assert g["worst_interim_drawdown"] == pytest.approx(-0.12)
    assert "path_risk" in g["warnings"] and "small_sample" not in g["warnings"]
    assert g["median_recovery_sessions"] == 3


def test_small_sample_and_unrecovered():
    dates, closes = _series([100, 90, 80, 85, 86])
    g = event_grid(dates, closes, [dates[0]], horizons=(2,))[2]
    assert "small_sample" in g["warnings"] and g["unrecovered"] == 1
    assert g["median_recovery_sessions"] is None and g["worst_endpoint"] == pytest.approx(-0.20)


def test_no_events_and_misaligned():
    dates, closes = _series([1, 2, 3])
    assert event_grid(dates, closes, [], horizons=(1,))[1]["warnings"] == ["no_events"]
    with pytest.raises(ValueError):
        event_grid(dates, [1, 2], [])
