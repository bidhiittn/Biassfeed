import datetime as dt

import pytest

from biasfeed import predmarket as P

EV = dt.datetime(2026, 11, 3, 0, tzinfo=dt.UTC)


def test_parse_kalshi():
    assert P.parse_kalshi({"last_price": 62}) == pytest.approx(0.62)
    assert P.parse_kalshi({"last_price": 0, "yes_bid": 40, "yes_ask": 44}) == pytest.approx(0.42)
    assert P.parse_kalshi({}) is None


def test_parse_polymarket():
    assert P.parse_polymarket({"outcomePrices": '["0.7","0.3"]'}) == pytest.approx(0.7)
    assert P.parse_polymarket({"outcomePrices": [0.1, 0.9]}) == pytest.approx(0.1)
    assert P.parse_polymarket({"outcomePrices": "garbage"}) is None
    assert P.parse_polymarket({"outcomePrices": '["1.7"]'}) is None


def test_event_weight_ramp_and_zero_after():
    assert P.event_weight(EV - dt.timedelta(days=20), EV) == 0.0
    assert P.event_weight(EV - dt.timedelta(days=7), EV) == pytest.approx(0.5)
    assert P.event_weight(EV - dt.timedelta(hours=1), EV) > 0.99
    assert P.event_weight(EV, EV) == 0.0
    assert P.event_weight(EV + dt.timedelta(days=1), EV) == 0.0


def test_driver_z():
    assert P.odds_reaction(0.6, 0.5) == pytest.approx(10.0)
    assert P.odds_driver_z(10.0, 1.0) == pytest.approx(1.0)
    assert P.odds_driver_z(100.0, 1.0) == 3.0 and P.odds_driver_z(10.0, 0.0) == 0.0
