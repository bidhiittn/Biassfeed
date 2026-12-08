import datetime as dt
import json

import pytest

from biasfeed import engine as E
from biasfeed.engine import DriverInput
from biasfeed.priced import STATUSES, driver_breakdown
from biasfeed.priced import already_priced as AP

CUT = dt.datetime(2026, 1, 14, 12, tzinfo=dt.UTC)
CFG = E.load_config()


def _run(inst, drivers, h="daily"):
    fv = E.FeatureVector(inst, h, CUT, tuple(DriverInput(n, z, CUT) for n, z in drivers))
    return E.run_engine(fv, CFG, n_reports_for_model=999, calibrated_bucket_n=999)


def test_new_driver_signs():
    for inst, sgn in (("NQ", 1), ("ES", 1), ("RTY", 1), ("GC", 1)):
        assert _run(inst, [("washout", 3)]).composite * sgn > 0
    assert all(_run(i, [("oil_risk_premium", 3)]).composite < 0 for i in ("NQ", "ES", "RTY"))
    assert _run("GC", [("oil_risk_premium", 3)]).composite > 0
    assert all(_run(i, [("equity_internals", 3)]).composite > 0 for i in ("NQ", "ES", "RTY"))
    assert _run("GC", [("equity_internals", 3)]).composite == 0.0
    assert all(_run(i, [("seasonal_analog", 3)]).composite > 0 for i in ("NQ", "ES", "RTY", "GC"))
    assert all(_run(i, [("inflation_pipeline", 3)]).composite < 0 for i in ("NQ", "ES", "RTY"))
    assert _run("GC", [("inflation_pipeline", 3)]).composite > 0


def test_p9_horizon_weights_present_and_not_silently_zero():
    got = [CFG["horizon_weights"][h]["P9"] for h in ("overnight", "rth", "daily", "weekly")]
    assert got == [0.3, 0.5, 0.5, 0.4]
    for h in ("overnight", "rth", "daily", "weekly"):
        assert _run("NQ", [("washout", 2)], h).composite != 0.0


def test_every_configured_driver_has_phrase_and_level():
    from biasfeed.narrative import PH
    from biasfeed.synth import LEVELS
    for name in CFG["drivers"]:
        assert name in PH and name in LEVELS
        assert not any(w in " ".join(PH[name]).lower() for w in ("bullish", "bearish"))
        assert all(i in CFG["betas"][t] for t in ("NQ", "ES", "RTY", "GC") for i in [name])


def test_already_priced_statuses():
    assert AP(applicable=False) == "not_applicable"
    assert AP(event_in_window=False) == "no_event"
    assert AP() == "unknown" and AP(surprise_z=1.0) == "unknown"
    assert AP(surprise_z=0.2, move_z=1.0) == "no_surprise"
    assert AP(surprise_z=2.0, move_z=4.0) == "overshoot"
    assert AP(surprise_z=2.0, move_z=2.0) == "priced"
    assert AP(surprise_z=2.0, move_z=1.0) == "partly"
    assert AP(surprise_z=2.0, move_z=0.0) == "not_priced"
    assert AP(surprise_z=2.0, move_z=-2.0) == "faded"
    assert AP(surprise_z=-2.0, move_z=-2.0, implied_sign=1) == "priced"
    assert {AP(surprise_z=2.0, move_z=m) for m in (4, 2, 1, 0, -2)} <= set(STATUSES)


def test_driver_breakdown_shares_sum_to_one():
    b = driver_breakdown({"washout": 0.1, "real_yield": -0.2, "policy_gap": -0.05, "oil_risk_premium": -0.05,
                          "unknown_driver": 0.1})
    assert pytest.approx(sum(x["share"] for x in b)) == 1.0
    assert {x["bucket"] for x in b} == {"positioning", "rates", "oil", "other"}
    assert [x for x in b if x["bucket"] == "rates"][0]["contribution"] == pytest.approx(-0.25)
    assert all(x["share"] == 0.0 for x in driver_breakdown({"washout": 0.0}))


def test_reports_carry_t11_fields_and_scorecard_records_one_thesis_each(run):
    rows = [json.loads(r[0]) for r in run.store.db.execute("SELECT content_json FROM report")]
    assert rows
    for r in rows:
        assert r["primary_horizon"] == r["horizon"]
        assert r["what_would_change_my_mind"] == r["invalidation"]
        assert r["already_priced"] in STATUSES
        assert len(r["catalysts"]) <= 3
        if r["driver_breakdown"]:
            assert sum(x["share"] for x in r["driver_breakdown"]) == pytest.approx(1.0, abs=1e-4) or all(
                x["share"] == 0 for x in r["driver_breakdown"])
        for c in r["catalysts"]:
            assert c["ts"] > r["evidence_cutoff"]
        assert all(v["horizon"] != r["horizon"] for v in r["secondary_views"])
    n_theses = run.scorecard.db.execute("SELECT COUNT(*) FROM thesis").fetchone()[0]
    # operator overrides are published outside the pipeline path and carry no model thesis
    assert n_theses == len([r for r in rows if not r.get("operator_adjusted")])
    graded = run.scorecard.db.execute("SELECT COUNT(*) FROM thesis WHERE grade IS NOT NULL").fetchone()[0]
    assert graded > 0
    assert run.scorecard.hit_rates()
