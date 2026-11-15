import datetime as dt

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from biasfeed import engine as E

CFG = E.load_config()
CUT = dt.datetime(2026, 9, 22, 17, 30, tzinfo=dt.UTC)


def fv(inst="NQ", h="overnight", drivers=(), **kw):
    return E.FeatureVector(inst, h, CUT, tuple(E.DriverInput(n, z, CUT - dt.timedelta(hours=age)) for n, z, age in drivers), **kw)


def run(*a, **kw):
    return E.run_engine(fv(*a, **kw), CFG, n_reports_for_model=999, calibrated_bucket_n=999)


def test_real_yield_up_is_bearish_nq_and_gold():
    for inst in ("NQ", "GC"):
        r = run(inst, drivers=[("real_yield", 3, 0), ("usd", 2, 0)])
        assert r.direction == "bearish" and r.composite < 0


def test_no_drivers_neutral_and_deterministic():
    a, b = run(drivers=[]), run(drivers=[])
    assert a.direction == "neutral" and a.inputs_hash == b.inputs_hash and a.composite == 0.0


def test_bounds_and_symmetry_for_regime_free_drivers():
    d = [("real_yield", 2.5, 1), ("liquidity", -1.0, 2), ("credit_stress", 0.5, 0)]
    up = run("ES", drivers=d)
    dn = run("ES", drivers=[(n, -z, a) for n, z, a in d])
    assert up.composite == pytest.approx(-dn.composite) and abs(up.composite) <= 1


@settings(max_examples=60, deadline=None)
@given(st.floats(0, 3), st.floats(0, 3))
def test_monotonic_hot_inflation_never_raises_nq_in_inflation_shock(z1, z2):
    reg = E.Regime("reflation", +1, 1.0)
    lo, hi = sorted((z1, z2))
    a = run("NQ", "rth", [("inflation_surprise", lo, 0)], regime=reg).composite
    b = run("NQ", "rth", [("inflation_surprise", hi, 0)], regime=reg).composite
    assert b <= a + 1e-12


def test_regime_flips_nq_growth_surprise_sign():
    pos = run("NQ", "rth", [("growth_surprise", 3, 0)], regime=E.Regime("reflation", +1))
    neg = run("NQ", "rth", [("growth_surprise", 3, 0)], regime=E.Regime("goldilocks", -1))
    assert pos.composite < 0 < neg.composite


def test_gold_inflation_sign_depends_on_quadrant():
    d = [("inflation_surprise", 3, 0)]
    assert run("GC", "rth", d).composite < 0
    assert run("GC", "rth", d, regime=E.Regime("stagflation", 1)).composite > 0


def test_decay_halves_each_half_life_and_rejects_lookahead():
    a = run("NQ", drivers=[("real_yield", 3, 0)]).composite
    b = run("NQ", drivers=[("real_yield", 3, CFG["half_life_hours"]["overnight"])]).composite
    assert b == pytest.approx(a / 2)
    with pytest.raises(ValueError):
        run("NQ", drivers=[("real_yield", 3, -1)])


def test_robust_z_uses_only_data_before_cutoff():
    base = dt.datetime(2024, 1, 1, tzinfo=dt.UTC)
    hist = [(base + dt.timedelta(days=i), float(i % 7)) for i in range(100)]
    cutoff = base + dt.timedelta(days=60)
    z1 = E.robust_z(5.0, hist, cutoff)
    poisoned = hist + [(cutoff + dt.timedelta(days=1), 1e9)] * 50  # future data must not change features
    assert E.robust_z(5.0, poisoned, cutoff) == z1
    assert abs(E.robust_z(1e9, hist, cutoff)) == 3.0
    assert E.robust_z(5.0, hist[:5], cutoff) == 0.0


def strong():
    return [("real_yield", 3, 0), ("usd", 3, 0), ("policy_hawkish_repricing", 3, 0), ("term_premium", 3, 0)]


def test_conviction_caps():
    r = E.run_engine(fv("NQ", drivers=strong()), CFG, n_reports_for_model=999, calibrated_bucket_n=999)
    assert r.conviction_label == "high" and r.caps_applied == []
    r = E.run_engine(fv("NQ", drivers=strong()), CFG)  # new model, uncalibrated: never High
    assert r.conviction_label == "medium" and "calibrating_high_locked" in r.caps_applied and r.calibration_status == "calibrating"
    assert E.run_engine(fv("NQ", drivers=strong(), data_quality=0.5), CFG, n_reports_for_model=999, calibrated_bucket_n=999).conviction_label == "low"
    assert run("NQ", drivers=strong(), major_data_at_0830=True).conviction_label == "medium"
    assert run("NQ", drivers=strong(), conflicting_event_ahead=True).conviction_label == "medium"
    mild = [("real_yield", 1.0, 0), ("usd", 1.0, 0)]
    assert run("NQ", drivers=mild, event_density_high=True).conviction_score < run("NQ", drivers=mild).conviction_score
    assert r.p_correct is None


def test_invalidation_delta_lands_on_neutral_boundary():
    d = [("real_yield", 1.5, 0), ("usd", 1.0, 0)]
    r = run("NQ", drivers=d)
    assert r.direction == "bearish" and r.invalidations
    tau = CFG["tau"]["overnight"]
    top = r.invalidations[0]
    shifted = [(n, z + (top["delta_z_to_neutral"] if n == top["driver"] else 0), 0) for n, z, _ in d]
    s2 = run("NQ", drivers=shifted).composite
    assert abs(s2) == pytest.approx(tau, abs=1e-4) and abs(s2) < tau
    assert run("NQ", drivers=shifted).direction == "neutral"


def test_hysteresis():
    tau, m = 0.2, 0.03
    assert not E.should_publish_update("bullish", -0.21, tau, m, 0)  # inside margin
    assert E.should_publish_update("bullish", -0.24, tau, m, 0)
    assert not E.should_publish_update("bullish", -0.5, tau, m, 3)  # rate limit
    assert E.should_publish_update("neutral", 0.25, tau, m, 1)
