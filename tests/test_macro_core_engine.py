import datetime as dt

import pytest

from biasfeed.macro_core import engine as E
from biasfeed.macro_core.config import load_map_config
from biasfeed.macro_core.types import Channel, Family, Horizon, Lens, MacroEvent, SourceRef

CFG = load_map_config()
NOW = dt.datetime(2026, 12, 8, 14, tzinfo=dt.UTC)
SRC = (SourceRef("test", "https://example.test/x", "2026-12-08T13:00:00Z"),)
BASKET = [CFG.universe[i] for i in CFG.basket]
COVERED = set(CFG.countries)


def ev(id_="e1", fam=Family.GEOPOLITICAL, ch=Channel.COMMODITY, prim=("SAU",), aff=(), m=0.8, d=1.0,
       age_h=1.0, **kw):
    return MacroEvent(id_, fam, f"event {id_}", prim, NOW - dt.timedelta(hours=age_h), m, SRC, ch, aff, d, 1.0, **kw)


def score(events, assets=BASKET, horizon=Horizon.DAILY, lens=Lens.ALL_MACRO, covered=COVERED, **kw):
    return E.score_countries(events, assets, NOW, horizon, lens, CFG, covered, **kw)


def test_event_validation():
    with pytest.raises(ValueError):
        MacroEvent("x", Family.CYBER, "t", ("USA",), NOW, 0.5, ())
    with pytest.raises(ValueError):
        ev(m=1.5)
    with pytest.raises(ValueError):
        MacroEvent("x", Family.CYBER, "t", ("USA",), dt.datetime(2026, 1, 1), 0.5, SRC)
    with pytest.raises(ValueError):
        ev(d=2.0)


def test_scores_bounded_and_missing_flagged():
    sc = score([ev(m=1.0), ev("e2", prim=("USA",), m=1.0)], covered={"SAU", "USA", "JPN"})
    assert all(0.0 <= s.impact <= 100.0 and -1.0 <= s.direction <= 1.0 for s in sc.values())
    assert sc["FRA"].has_data is False and sc["FRA"].impact == 0.0 and sc["SAU"].has_data
    assert sc["JPN"].has_data and sc["JPN"].impact >= 0.0   # covered, quiet != no data


def test_monotone_in_magnitude_and_adding_events_never_reduces():
    lo, hi = score([ev(m=0.2)]), score([ev(m=0.9)])
    assert all(hi[c].impact >= lo[c].impact - 1e-9 for c in lo) and hi["SAU"].impact > lo["SAU"].impact
    base = score([ev()])
    more = score([ev(), ev("e2", Family.CYBER, Channel.RISK_SENTIMENT, ("USA",), m=0.7)])
    assert all(more[c].impact >= base[c].impact - 1e-9 for c in base)


def test_polarity_flips_direction_not_impact():
    up, dn = score([ev(d=1.0)]), score([ev(d=-1.0)])
    assert up["SAU"].impact == pytest.approx(dn["SAU"].impact)
    assert up["SAU"].direction == pytest.approx(-dn["SAU"].direction) and up["SAU"].direction != 0


def test_scheduled_future_has_zero_direction_but_nonzero_impact():
    f = ev("fut", Family.MONETARY, Channel.RATES, ("USA",), d=1.0, age_h=-3.0, scheduled=True)
    s = score([f])["USA"]
    assert s.impact > 0 and s.direction == 0.0
    nf = ev("fut2", Family.MONETARY, Channel.RATES, ("USA",), age_h=-3.0, scheduled=False)  # unscheduled future
    assert score([nf])["USA"].impact == 0.0


def test_single_narrow_exposure_asset_dims_the_world():
    cl = [CFG.universe["future:CL"]]
    narrow = [CFG.universe["etf:EWZ"]]  # Brazil only
    events = [ev("a", prim=("SAU", "XHRM"), m=0.9), ev("b", Family.MONETARY, Channel.RATES, ("USA",), m=0.9),
              ev("c", Family.GEOECONOMIC, Channel.SANCTIONS, ("RUS",), m=0.9, structural=True)]
    wide = score(events)
    one = score(events, narrow)
    lit = lambda sc: sum(1 for s in sc.values() if s.impact > 5)  # noqa: E731
    assert lit(one) < lit(wide) and sum(s.impact for s in one.values()) < 0.5 * sum(s.impact for s in wide.values())
    assert score(events, cl)["SAU"].impact > 0


def test_lens_filtering():
    events = [ev("g"), ev("c", Family.CYBER, Channel.RISK_SENTIMENT, ("USA",), m=0.9)]
    cy = score(events, lens=Lens.CYBER)
    assert cy["USA"].impact > 0 and cy["SAU"].primary_impact == 0.0   # SAU only receives typed spillover
    assert not any(d.kind == "primary" for d in cy["SAU"].drivers)
    geo = score(events, lens=Lens.GEOPOLITICAL)
    assert geo["SAU"].impact > 0 and not any(d.family == Family.CYBER for d in geo["USA"].drivers)
    mon = score(events, lens=Lens.MONETARY_LIQUIDITY)
    assert all(s.impact == 0.0 for s in mon.values())


def test_spillover_primary_only_capped_and_typed():
    sc = score([ev("r", Family.GEOECONOMIC, Channel.SANCTIONS, ("RUS",), m=1.0)], [CFG.universe["future:ES"]])
    # ES has no Russia exposure -> no primary anywhere -> no spillover (spillover never seeds itself)
    assert all(s.impact == 0 for s in sc.values())
    sc = score([ev("u", Family.GEOPOLITICAL, Channel.RISK_SENTIMENT, ("USA",), m=1.0)])
    p = sc["USA"].primary_impact
    assert p > 0
    for s in sc.values():
        for d in s.drivers:
            if d.kind == "spillover" and d.source_iso3 == "USA":
                assert d.edge_type and d.points <= 0.6 * p + 1e-9
    assert sc["CAN"].spillover_impact > 0 and sc["CAN"].primary_impact >= 0


def test_driver_shares_sum_to_one_and_clip_rescales():
    sc = score([ev(f"x{i}", Family.GEOPOLITICAL, Channel.RISK_SENTIMENT, ("USA", "CHN"), m=1.0) for i in range(30)])
    for s in sc.values():
        if s.has_data and s.impact > 0:
            assert sum(d.share for d in s.drivers) == pytest.approx(1.0)
            assert sum(d.points for d in s.drivers) == pytest.approx(s.impact, rel=1e-6)
    assert max(s.impact for s in sc.values()) <= 100.0


def test_time_kernels():
    assert E.decay_weight(96, 96) == 0.5
    assert E.horizon_factor(5, 12) == 1.0 and E.horizon_factor(24, 12) == 0.5 and E.horizon_factor(1000, 12) == 0.15
    assert E.horizon_factor(1000, 12, structural=True) == 1.0
    assert E.forward_weight(3, 7, 1.0) == 1.0 and E.forward_weight(14, 7, 1.0) == 0.5 and E.forward_weight(700, 7, 1.0) == 0.1
    old = ev(age_h=200.0)
    assert E.event_weight(old, NOW, Horizon.OVERNIGHT, CFG) < E.event_weight(old, NOW, Horizon.WEEKLY, CFG)


def test_magnitude_normalizers():
    assert E.scheduled_magnitude(-1.5) == 0.5 and E.scheduled_magnitude(9) == 1.0
    assert E.cb_magnitude(12.0, 8.0) == 0.5
    assert 0 <= E.cyber_magnitude(CFG, 1, 1, 1, 1) <= 1 and E.cyber_magnitude(CFG, 0, 0, 0, 0) == 0
    assert E.geopolitical_magnitude(CFG, 1, 1, 1, 1) == pytest.approx(1.0)
    assert E.geoeconomic_magnitude(CFG, 0.05, 1, 1) == pytest.approx(1.0)
    assert E.geoeconomic_magnitude(CFG, 0.025, 0, 0) == pytest.approx(0.2)


def test_kappa_calibration_and_brightness():
    k = E.calibrate_kappa([0.1, 0.2, 0.3], 40.0)
    import math
    assert 100 * math.tanh(k * 0.2) == pytest.approx(40.0)
    with pytest.raises(ValueError):
        E.calibrate_kappa([0, 0], 40)
    assert E.brightness(0) == 0 and E.brightness(100) == 1 and E.brightness(50) > 0.5 ** 1.0


def test_snapshot_id_deterministic_and_sensitive():
    av = E.asset_weights(BASKET)
    a = E.snapshot_id([ev()], av, NOW, Horizon.DAILY, Lens.ALL_MACRO, CFG, COVERED)
    assert a == E.snapshot_id([ev()], av, NOW, Horizon.DAILY, Lens.ALL_MACRO, CFG, COVERED)
    assert a != E.snapshot_id([ev(m=0.7)], av, NOW, Horizon.DAILY, Lens.ALL_MACRO, CFG, COVERED)
    assert score([ev()])["SAU"].impact == score([ev()])["SAU"].impact


def test_asset_weights():
    w = E.asset_weights(BASKET)
    assert sum(w.values()) == pytest.approx(1.0)
    u = E.asset_weights(BASKET, {BASKET[0].id: 3.0, BASKET[1].id: 1.0})
    assert u[BASKET[0].id] == 0.75 and u[BASKET[2].id] == 0.0
    with pytest.raises(ValueError):
        E.asset_weights([])
