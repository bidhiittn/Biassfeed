import math

import pytest

from biasfeed import central_banks as CB
from biasfeed import consumer as CO
from biasfeed import econ as EC
from biasfeed import fed as F


def test_rules_known_values_and_gap_sign():
    assert F.taylor_1993(3, 1) == pytest.approx(6.0) and F.balanced_approach(3, 1) == pytest.approx(6.5)
    assert F.inertial(4.0, 3, 1) == pytest.approx(0.85 * 4 + 0.15 * 6.5)
    r = F.rule_rates(3, 1, 4.0)
    assert r["mean"] == pytest.approx((6.0 + 6.5 + 4.375) / 3)
    g = F.policy_gap_bp(4.5, r)
    assert g["balanced"] == pytest.approx(200.0) and g["mean"] > 0  # market below the rules => positive gap (hawkish risk)
    assert F.policy_gap_bp(7.0, r)["balanced"] < 0


def test_futures_implied_path():
    r1 = F.meeting_implied_rate(94.7283, 5.33, 16, 30)
    assert r1 == pytest.approx(5.205, abs=1e-3) and F.prob_move(r1, 5.33) == pytest.approx(-0.5, abs=0.01)
    assert F.meeting_implied_rate(95.0, 5.0, 28, 30) is None  # too few days left to be reliable
    assert F.prob_move(9, 5) == 1.0 and F.prob_move(0, 5) == -1.0


HAWKISH = "Inflation remains elevated. The Committee anticipates further tightening may be appropriate. The labor market remains strong."
DOVISH = "Inflation has eased. The Committee sees downside risks to employment. The Committee will consider lowering the target range."


def test_lexicon_levels_and_diff_surprise():
    assert F.score_text(HAWKISH) > 0.5 > -0.5 > F.score_text(DOVISH) and F.score_text("The weather is mild today.") == 0.0
    d = F.diff_statements(HAWKISH, DOVISH)
    assert d["delta"] < -0.5 and d["added"] and d["removed"]
    same = F.diff_statements(HAWKISH, HAWKISH)
    assert same["delta"] == 0.0 and not same["added"] and not same["removed"]  # unchanged text carries no surprise
    # the surprise is the diff, not the level: a hawkish statement made less hawkish is a dovish surprise
    softer = "Inflation remains elevated. The labor market remains strong. Policy is sufficiently restrictive."
    assert F.diff_statements(HAWKISH, softer)["delta"] < 0 < F.score_text(softer)


def test_communication_weighting_and_dots():
    assert F.communication_surprise([(1.0, "chair", False), (-1.0, "non_voter", False)]) == pytest.approx((1.0 - 0.25) / 1.25)
    assert F.communication_surprise([(1.0, "chair", True), (-1.0, "chair", False)]) == pytest.approx(-1 / 3)
    assert F.communication_surprise([]) == 0.0
    d = F.dots_summary([3.5, 3.5, 3.75, 3.75, 3.75, 4.0, 4.0, 4.25], prior_median=4.0)
    assert d["median"] == 3.75 and d["shift_bp"] == -25.0 and isinstance(d["dispersed"], bool)


def test_central_bank_analytics():
    assert CB.net_liquidity(3.2, 0.4, 0.8) == pytest.approx(2.8)
    series = [3.0] * 20 + [3.0 - 0.05 * k for k in range(1, 26)]
    assert CB.liquidity_impulse(series) < 0 and CB.liquidity_impulse([3.0 + 0.02 * k for k in range(40)]) > 0
    with pytest.raises(ValueError):
        CB.liquidity_impulse([1, 2, 3])
    assert CB.funding_stress(4.35, 4.40)["level"] == "normal" and CB.funding_stress(4.45, 4.40)["level"] == "watch" and CB.funding_stress(4.50, 4.40)["level"] == "stress"
    assert CB.stance([-25, -25]) == "easing" and CB.stance([25, 0, 0]) == "tightening" and CB.stance([10, -10]) == "hold"
    assert CB.rate_differential(4.5, 2.5, 2.4, 1.9)["real"] == pytest.approx(1.5)
    assert CB.boj_carry_unwind_flag(2.0, 20, -4) and not CB.boj_carry_unwind_flag(2.0, 20, -1)
    assert CB.global_net_liquidity_usd(7.0, 6.0, 700.0, 1.1, 140.0) == pytest.approx(7.0 + 6.6 + 5.0)
    assert CB.lender_of_last_resort_flag(12e9, 0) == ["standing_repo_heavy"]


def hist(base, n=60, step=0.0):
    return [base + ((i * 7) % 11 - 5) * 0.1 + step * i for i in range(n)]


def test_consumer_health_composite_flags_and_missing():
    h = {k: hist(1.0) for k in CO.COMPONENTS}
    strong = {k: 1.0 + (0.5 if s > 0 else -0.5) * 3 for k, (_, s) in CO.COMPONENTS.items()}
    weak = {k: 1.0 - (0.5 if s > 0 else -0.5) * 3 for k, (_, s) in CO.COMPONENTS.items()}
    a, b = CO.consumer_health(strong, h), CO.consumer_health(weak, h)
    assert a["score"] > 0.3 > -0.3 > b["score"] and abs(CO.driver_z(a["score"])) <= 3
    weak2 = dict(weak, real_disp_income_yoy=-1.0, saving_rate=3.0)
    assert {"credit_strain", "buffer_depleted"} <= set(CO.consumer_health(weak2, h)["flags"])
    part = CO.consumer_health({"sentiment": 2.0}, {"sentiment": hist(1.0)})
    assert part["coverage"] == pytest.approx(0.10) and "claims_4wk" in part["missing"] and part["score"] > 0  # renormalized, not zero-filled
    assert CO.ann3m([100, 100.5, 101, 101.5]) == pytest.approx(((101.5 / 100) ** 4 - 1) * 100) and CO.real_wage_growth(4.1, 3.0) == pytest.approx(1.1)
    with pytest.raises(ValueError):
        CO.ann3m([1, 2])


def test_economic_data_tools():
    h = [0.1, -0.1, 0.2, -0.2, 0.1, -0.1, 0.15, -0.15, 0.05, -0.05]
    z = EC.surprise_z(0.3, 0.1, h)
    assert z == pytest.approx(0.2 / (sum(x * x for x in h) / len(h)) ** 0.5) and EC.surprise_z(1, 0, [0.1] * 3) is None and EC.surprise_z(1, 0, [0.0] * 10) is None
    assert EC.surprise_index([(0, 2.0), (45, 0.0)]) == pytest.approx(2.0 / 1.5) and EC.surprise_index([]) == 0.0
    flat = [3.6, 3.6, 3.5, 3.5, 3.5, 3.6, 3.6, 3.5, 3.6, 3.6, 3.5, 3.6, 3.6, 3.6, 3.6]
    assert not EC.sahm_rule(flat)["triggered"]
    up = flat[:-3] + [4.0, 4.2, 4.4]
    s = EC.sahm_rule(up)
    assert s["triggered"] and s["gap_pp"] >= 0.5
    assert EC.estrella_mishkin(0.0) == pytest.approx(0.2969, abs=1e-3) and EC.estrella_mishkin(-1.0) == pytest.approx(0.540, abs=1e-3) and EC.estrella_mishkin(2.0) < 0.05
    assert [EC.curve_move(*x) for x in ((-20, -5), (-5, -20), (10, 25), (25, 10), (-5, -5))] == ["bull_steepener", "bull_flattener", "bear_steepener", "bear_flattener", "parallel"]
    assert EC.inflation_regime(2.3, 3.0, 2.0) == "anchored" and EC.inflation_regime(2.3, 3.0, 4.0) == "upside-biased" and EC.inflation_regime(3.2, 3.0, 2.0) == "unanchored"
    d = EC.decompose([("shelter", 0.35, 5.0), ("supercore", 0.30, 4.0), ("goods", 0.25, -1.0), ("energy", 0.10, 10.0)])
    assert d["supercore"] == 4.0 and d["total"] == pytest.approx(1.75 + 1.2 - 0.25 + 1.0)
    assert [EC.quadrant(*x) for x in ((1, -1), (1, 1), (-1, 1), (-1, -1))] == ["goldilocks", "reflation", "stagflation", "deflation_scare"]
    r = EC.regime(-1, 1, -1)
    assert (r.quadrant, r.stock_bond_corr_sign) == ("stagflation", -1) and 0.3 <= r.clarity <= 1.0
    assert EC.growth_impulse(1, 1, 1) == pytest.approx(1 / 3) and EC.inflation_impulse(2, 0) == 1.0 and math.isfinite(EC.estrella_mishkin(5))
