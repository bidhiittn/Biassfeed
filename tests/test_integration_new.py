import datetime as dt
import json

import pytest

from biasfeed import engine as E
from biasfeed import features, kb, research, validators
from biasfeed.engine import DriverInput
from biasfeed.narrative import LLMNarrative, TemplateNarrative
from biasfeed.pipeline import Pipeline
from biasfeed.snapshot import connect

CFG = E.load_config()
CUT = dt.datetime(2026, 9, 22, 17, 30, tzinfo=dt.timezone.utc)


def fv(inst, drivers, **kw):
    return E.FeatureVector(inst, "daily", CUT, tuple(DriverInput(n, z, CUT) for n, z in drivers), **kw)


def run(inst, drivers, **kw):
    return E.run_engine(fv(inst, drivers, **kw), CFG, n_reports_for_model=999, calibrated_bucket_n=999)


def test_new_drivers_have_sane_signs():
    for inst in ("NQ", "ES", "RTY", "GC"):
        assert run(inst, [("fed_communication", 3)]).composite < 0 and run(inst, [("policy_gap", 3)]).composite < 0
        assert run(inst, [("research_signal", 3)]).composite > 0
    assert run("RTY", [("consumer_strength", 3)]).composite > 0 > run("GC", [("consumer_strength", 3)]).composite


def test_fragility_dampens_bullish_conviction_never_direction():
    d = [("liquidity", 1.5), ("revisions", 1.0)]
    calm, hot = run("NQ", d, fragility=0.3), run("NQ", d, fragility=1.0)
    assert calm.direction == hot.direction == "bullish" and calm.composite == hot.composite
    assert hot.conviction_score == pytest.approx(calm.conviction_score * 0.7) and "fragility_dampener" in hot.caps_applied
    assert "fragility_dampener" not in run("NQ", d, fragility=0.6).caps_applied
    bear = [("real_yield", 3.0), ("usd", 2.0)]
    assert run("NQ", bear, fragility=1.0).conviction_score == run("NQ", bear, fragility=0.0).conviction_score  # bearish unaffected
    assert run("NQ", bear, fragility=1.0).inputs_hash != run("NQ", bear, fragility=0.0).inputs_hash


def test_reports_carry_history_context_and_refs(run):
    rows = [json.loads(r[0]) for r in run.store.db.execute("SELECT content_json FROM report")]
    with_ctx = [r for r in rows if r["history_context"]]
    assert all("poor timing" in r["history_context"]["text"] and r["history_context"]["refs"] for r in with_ctx)
    assert all("doctrine_refs" in r for r in rows)


def test_validator_blocks_copied_book_text():
    chunk = "the lender of last resort must act decisively to stop the panic from spreading across the financial system today and tomorrow"
    base = {"evidence_cutoff": "2026-09-22T17:30:00-04:00", "prepared_at": "2026-09-22T17:50:00-04:00", "bias": "bearish", "horizon": "daily",
            "conviction": {"label": "low"}, "disclaimer": "not investment advice", "why_this_window": "Short.",
            "key_reasons": [{"pillar": "rates", "text": "Ten year real yield at 2.1 percent.", "evidence_ids": ["e1"]}],
            "main_idea": "Bearish, with low conviction. " + chunk + " and real yields at 2.1 percent weigh on valuations while the front end stays firm and credit spreads are steady overall."}
    packet = {"numbers": [], "doctrine": [{"ref": "[KIN]", "text": chunk}],
              "evidence_items": [{"id": "e1", "source_ts": "2026-09-22T16:00:00-04:00", "numbers": [2.1]}, {"id": "e2", "source_ts": "2026-09-22T12:00:00-04:00", "numbers": []}]}
    assert "copied_doctrine" in {f.rule for f in validators.validate_report(base, packet)}
    packet["doctrine"] = []
    assert "copied_doctrine" not in {f.rule for f in validators.validate_report(base, packet)}


def test_pipeline_with_kb_retrieves_and_falls_back_when_llm_copies(world):
    db = kb.connect(":memory:")
    kb.ingest_text(db, "KIN", "Chapter 1\n" + ("monetary policy financial conditions credit liquidity panic leverage regime " * 100))
    p = Pipeline(world, kb=db)
    p.run_day(world.days[80])
    reps = [json.loads(r[0]) for r in p.store.db.execute("SELECT content_json FROM report")]
    assert p.stats["held"] == 0 and all(r["doctrine_refs"] and r["doctrine_refs"][0].startswith("[KIN ch.1") for r in reps)

    class Copier:
        version = "copier"
        def generate(self, packet):
            out = TemplateNarrative().generate(packet)
            out["main_idea"] += " " + packet["doctrine"][0]["text"].split(". ")[0][:400]
            return out
    p2 = Pipeline(world, kb=db, narrator=LLMNarrative(lambda s, pk: Copier().generate(pk)))
    p2.run_day(world.days[81])
    assert p2.stats["degraded_narratives"] > 0 and p2.stats["held"] == 0


def seeded():
    d = connect()
    for sid, title, text, pub in [(1, "TGA rebuild and reserve scarcity", "Treasury general account rebuild and reserve scarcity.", "2026-09-01"),
                                   (28, "Basis trade leverage", "Hedge fund basis trade leverage and margin.", "2026-09-05")]:
        research.ingest_document(d, research.Document(sid, title, f"https://x/{sid}", pub, text))
    return d


def test_research_driver_signs_and_absence():
    now = dt.datetime(2026, 9, 10, 12, tzinfo=dt.timezone.utc)
    assert features.research_driver(connect(), "NQ", now) is None
    drv = features.research_driver(seeded(), "NQ", now)
    assert drv.name == "research_signal" and drv.z < 0 and drv.observed_at <= now and abs(drv.z) <= 3
    assert features.research_driver(seeded(), "GC", now) is not None
    assert features.research_driver(seeded(), "NQ", dt.datetime(2026, 8, 1, tzinfo=dt.timezone.utc)) is None  # no look-ahead


def test_consumer_policy_gap_and_fed_drivers():
    from biasfeed import consumer as CO
    from biasfeed import fed
    h = {k: [1.0 + ((i * 7) % 11 - 5) * 0.1 for i in range(60)] for k in CO.COMPONENTS}
    vals = {k: 1.0 + (1.5 if s > 0 else -1.5) for k, (_, s) in CO.COMPONENTS.items()}
    d, r = features.consumer_driver(vals, h, CUT)
    assert d.z > 0 and r["coverage"] == pytest.approx(1.0)
    none, r2 = features.consumer_driver({"sentiment": 2.0}, {"sentiment": h["sentiment"]}, CUT)
    assert none is None and r2["coverage"] < 0.5
    rules = fed.rule_rates(3, 1, 4.0)
    assert features.policy_gap_driver(3.0, rules, CUT).z > 0 > features.policy_gap_driver(9.0, rules, CUT).z
    assert features.fed_communication_driver([(-1.0, "chair", False)], CUT).z == -3.0
