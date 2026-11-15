import datetime as dt
import json

import pytest

from biasfeed import contracts, validators
from biasfeed import windows as W
from biasfeed.narrative import LLMNarrative, TemplateNarrative
from biasfeed.pipeline import Pipeline
from biasfeed.synth import SynthWorld


def test_world_is_deterministic_and_labeled():
    a = SynthWorld(end=dt.date(2023, 3, 31), seed=3)
    b = SynthWorld(end=dt.date(2023, 3, 31), seed=3)
    assert a.state[a.days[10]].z == b.state[b.days[10]].z and a.rets == b.rets
    assert SynthWorld(end=dt.date(2023, 3, 31), seed=4).rets != a.rets


def test_prices_chain_across_sessions(world):
    d = world.days[20]
    on, rth = W.overnight(world.cal, d), W.rth(world.cal, d)
    po, pc, path = world.window_prices("ES", on)
    assert po > 0 and pc > 0 and path and path[-1] == pytest.approx(pc)
    daily = W.daily(world.cal, d)
    po_d, pc_d, _ = world.window_prices("ES", daily)
    _, pc_r, _ = world.window_prices("ES", rth)
    assert po_d == pytest.approx(po)
    nxt = W.daily(world.cal, world.days[21])
    assert world.window_prices("ES", nxt)[0] == pytest.approx(pc_d)  # next day opens where this one closed
    assert pc_r > 0


def test_no_lookahead_in_features(world):
    d = world.days[30]
    cut = dt.datetime.combine(d, dt.time(8, 45), tzinfo=W.NY)
    drivers, _ = world.drivers_for("rth", d, cut, with_shocks=True)
    assert all(x.observed_at <= cut for x in drivers)
    cut_on = dt.datetime.combine(d - dt.timedelta(days=1), dt.time(17, 30), tzinfo=W.NY)
    drivers, _ = world.drivers_for("overnight", d, cut_on, with_shocks=False)
    assert all(x.observed_at <= cut_on for x in drivers)


def test_pipeline_publishes_valid_immutable_reports(run):
    assert run.stats["held"] == 0 and run.stats["published"] > 500 and run.store.verify_chain()
    r = json.loads(run.store.db.execute("SELECT content_json FROM report ORDER BY seq DESC LIMIT 1").fetchone()[0])
    assert r["schema"] == "report.v1" and r["synthetic"] is True and "not investment advice" in r["disclaimer"].lower()
    assert r["bias"] in ("bullish", "bearish", "neutral") and r["conviction"]["label"] in ("low", "medium", "high")
    assert dt.datetime.fromisoformat(r["evidence_cutoff"]) < dt.datetime.fromisoformat(r["prepared_at"])


def test_high_conviction_locked_until_calibrated(run):
    rows = run.led.db.execute("SELECT label, MIN(cutoff_ts) t FROM bias_run WHERE label='high'").fetchall()
    assert rows[0]["label"] is None  # short synthetic run never accumulates 100 graded High-bucket calls
    caps = run.led.db.execute("SELECT COUNT(*) FROM bias_run WHERE raw_label='high' AND label!='high'").fetchone()[0]
    assert caps > 0


def test_outcomes_graded_after_close_and_not_before(run):
    n = run.led.db.execute("SELECT COUNT(*) FROM outcome").fetchone()[0]
    assert n > 0
    bad = run.led.db.execute("SELECT COUNT(*) FROM outcome o JOIN bias_run r USING(report_key) WHERE o.graded_ts < r.window_end_ts").fetchone()[0]
    assert bad == 0


def test_calibration_uses_only_prior_graded_data(run):
    first_p = run.led.db.execute("SELECT MIN(cutoff_ts) FROM bias_run WHERE p_correct IS NOT NULL").fetchone()[0]
    first_g = run.led.db.execute("SELECT MIN(graded_ts) FROM outcome").fetchone()[0]
    assert first_p is None or first_p > first_g


def test_llm_failure_falls_back_to_template(world):
    class Bad:
        version = "bad"
        def generate(self, packet):
            return {"main_idea": "Buy now with a stop loss. 99999.", "key_reasons": [], "support": [], "counter": [], "why_this_window": "x"}
    p = Pipeline(world, narrator=Bad())
    p.run_day(world.days[40])
    assert p.stats["degraded_narratives"] > 0 and p.stats["held"] == 0
    r = json.loads(p.store.db.execute("SELECT content_json FROM report LIMIT 1").fetchone()[0])
    assert r["narrative_degraded"] is True and validators.DISCLAIMER_MARKER in r["disclaimer"].lower()


def test_llm_exception_also_falls_back(world):
    def boom(system, packet):
        raise RuntimeError("provider down")
    p = Pipeline(world, narrator=LLMNarrative(boom))
    p.run_day(world.days[41])
    assert p.stats["held"] == 0 and p.stats["degraded_narratives"] > 0


def test_template_narrative_across_many_states_passes_validators(run):
    assert run.stats["held"] == 0
    assert TemplateNarrative().version


def test_kill_switch_caps_high(world):
    p = Pipeline(world)
    p.led.set_flag("kill_switch", "1")
    p.run_day(world.days[45])
    assert p.led.db.execute("SELECT COUNT(*) FROM bias_run WHERE label='high'").fetchone()[0] == 0


def test_shadow_run_does_not_publish(world):
    sh = Pipeline(world, model_id="challenger", shadow=True)
    sh.run_day(world.days[46])
    assert sh.store.db.execute("SELECT COUNT(*) FROM report").fetchone()[0] == 0
    assert sh.led.db.execute("SELECT COUNT(*) FROM bias_run WHERE shadow=1").fetchone()[0] > 0


def test_contracts_and_rolls():
    assert contracts.symbol("ES", dt.date(2026, 3, 11)) == "ESH2026" and contracts.symbol("ES", dt.date(2026, 3, 12)) == "ESM2026"
    assert contracts.roll_date("NQ", 2026, 3) == dt.date(2026, 3, 12)
    assert contracts.symbol("ES", dt.date(2026, 12, 20)) == "ESH2027"
    assert contracts.symbol("GC", dt.date(2026, 1, 10)) == "GCG2026"
    assert len(contracts.roll_dates("ES", dt.date(2026, 1, 1), dt.date(2026, 12, 31))) == 4
