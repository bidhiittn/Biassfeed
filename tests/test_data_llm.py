import datetime as dt
import io
import json
import random
import urllib.error

import pytest

from biasfeed import features, ingest
from biasfeed.analysis import AnalysisService
from biasfeed.api import create_app
from biasfeed.cmecal import NY
from biasfeed.connectors.base import RawBatch
from biasfeed.llm import AnthropicClient, LLMError, LLMFormatError, extract_json, narrative_complete
from biasfeed.narrative import LLMNarrative, TemplateNarrative
from biasfeed.pipeline import Pipeline
from biasfeed.snapshot import connect

NOW = dt.datetime(2026, 9, 23, 8, 45, tzinfo=NY)


def batch(rows, payload=b"x", source="fred"):
    return RawBatch(source, "http://u?api_key=***", NOW, payload, rows)


def row(sid, d, v, rt=None):
    return {"series_id": sid, "obs_date": d, "value": v, "realtime_start": rt or d, "realtime_end": "9999-12-31"}


def test_ingest_idempotent_dedupes_raw_and_keeps_revisions():
    ing = ingest.Ingestor()
    b = batch([row("X", "2026-09-01", 1.0), row("X", "2026-09-02", 2.0)], b"p1")
    assert ing.store(b) == 2 and ing.store(b) == 0
    assert ing.db.execute("SELECT COUNT(*) FROM raw_payload").fetchone()[0] == 1
    assert ing.store(batch([row("X", "2026-09-02", 2.5, rt="2026-09-10")], b"p2")) == 1  # revision = new vintage row
    assert ing.db.execute("SELECT COUNT(*) FROM observation WHERE series_id='X'").fetchone()[0] == 3


def test_point_in_time_vintages_and_availability_lag():
    ing = ingest.Ingestor()
    ing.store(batch([row("X", "2026-09-02", 2.0)], b"a"), "fred")
    ing.store(batch([row("X", "2026-09-02", 2.5, rt="2026-09-10")], b"b"), "fred")
    at = lambda d, h=12: dt.datetime(*d, h, tzinfo=NY)  # noqa: E731
    assert ingest.history_asof(ing.db, "X", at((2026, 9, 2))) == []  # same day: fred lag is 24h, not yet knowable
    assert ingest.history_asof(ing.db, "X", at((2026, 9, 5))) == [("2026-09-02", 2.0)]  # first release
    assert ingest.history_asof(ing.db, "X", at((2026, 9, 12))) == [("2026-09-02", 2.5)]  # revised vintage once published


def test_failing_connector_logged_never_raised_and_health_degrades():
    ing = ingest.Ingestor()
    def boom():
        raise ConnectionError("down")
    assert ing.run("treasury_par", boom) == 0
    assert ing.db.execute("SELECT ok, error FROM ingest_log").fetchone() == (0, "ConnectionError")
    h = ingest.health(ing.db, NOW)
    assert all(v["stale"] for v in h.values()) and ingest.data_quality(h) == 0.5


def seed_series(db, sid, n=400, jump=0.0, seed=1, end=dt.date(2026, 9, 21)):
    rng = random.Random(seed)
    v, rows, d = 2.0, [], end - dt.timedelta(days=n)
    while d <= end:
        if d.weekday() < 5:
            v += rng.gauss(0, 0.03) + (jump if d > end - dt.timedelta(days=6) else 0.0)
            rows.append(row(sid, d.isoformat(), round(v, 4)))
        d += dt.timedelta(days=1)
    ingest.Ingestor(db).store(batch(rows, sid.encode(), "treasury_par"), "treasury_par")


def test_features_pit_and_missing_reporting():
    db = connect()
    for sid in ("UST_REAL_10YR", "UST_PAR_2YR", "UST_PAR_10YR"):
        seed_series(db, sid, jump=0.08 if sid == "UST_REAL_10YR" else 0.0, seed=hash(sid) % 100)
    drivers, missing = features.compute_drivers(db, NOW)
    by = {d.name: d for d in drivers}
    assert by["real_yield"].z > 1.5 and "term_premium" in missing and "credit_stress" in missing
    assert all(d.observed_at <= NOW for d in drivers)
    future = [row("UST_REAL_10YR", f"2026-09-{d}", -9.0) for d in ("24", "25", "28", "29")]  # published after the cutoff
    ingest.Ingestor(db).store(batch(future, b"future", "treasury_par"), "treasury_par")
    d2, _ = features.compute_drivers(db, NOW)
    assert {d.name: d.z for d in d2}["real_yield"] == pytest.approx(by["real_yield"].z)
    assert [d.z for d in features.compute_drivers(db, NOW)[0]] == [d.z for d in d2]  # deterministic


def test_event_surprise_driver_window_and_cutoff():
    db = connect()
    t = NOW.timestamp()
    db.executemany("INSERT INTO event VALUES(?,?,?,?,?,?,?,?,?)", [
        ("c1", "CPI", t - 900, "high", 0.3, 0.3, 0.4, 2.0, "t"), ("c2", "CPI", t + 3600, "high", 0.3, 0.3, 0.5, 3.0, "t"),
        ("n1", "NFP", t - 3 * 86400, "high", 1, 1, 1, 1.0, "t")])
    d = features.event_surprise_driver(db, "inflation_surprise", ("CPI", "PCE"), NOW)
    assert d.z == 2.0 and d.observed_at <= NOW  # future print excluded
    assert features.event_surprise_driver(db, "growth_surprise", ("NFP",), NOW) is None  # older than 24h


class FakeHttp:
    def __init__(self, *responses):
        self.responses, self.calls = list(responses), []

    def post(self, url, body, headers=None):
        self.calls.append((url, json.loads(body), headers))
        r = self.responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return json.dumps({"content": [{"type": "text", "text": r}]}).encode()


def http_err(code):
    return urllib.error.HTTPError("u", code, "x", {}, io.BytesIO(b""))


def test_extract_json_variants():
    assert extract_json('```json\n{"a":1}\n```') == {"a": 1} and extract_json('noise {"a":2} tail') == {"a": 2}
    for bad in ("no json", "[1,2]", "{broken"):
        with pytest.raises(LLMFormatError):
            extract_json(bad)


def test_client_headers_retry_and_key_never_leaks():
    h = FakeHttp(http_err(429), '{"ok": true}')
    c = AnthropicClient(api_key="sk-secret-123", http=h, sleep=lambda s: None)
    assert c.complete_json("sys", {"x": 1}, ("ok",)) == {"ok": True} and len(h.calls) == 2
    _, body, hdr = h.calls[0]
    assert hdr["x-api-key"] == "sk-secret-123" and body["system"] == "sys" and body["temperature"] == 0
    for bad in (http_err(401), OSError("net")):
        c2 = AnthropicClient(api_key="sk-secret-123", http=FakeHttp(bad, bad, bad), sleep=lambda s: None)
        with pytest.raises(LLMError) as ex:
            c2.complete_text("s", "u")
        assert "sk-secret" not in str(ex.value) and "sk-secret" not in repr(ex.value)
    with pytest.raises(LLMFormatError):
        AnthropicClient(api_key="k", http=FakeHttp('{"a":1}')).complete_json("s", {}, ("b",))
    with pytest.raises(LLMError):
        AnthropicClient(api_key="", http=FakeHttp()).complete_text("s", "u")


class DelegatingClient:
    """Stands in for the provider: returns what a well-behaved model would, built from the packet."""
    model, available = "fake", True

    def complete_json(self, system, payload, required=()):
        return TemplateNarrative().generate(payload)


def test_llm_narrative_end_to_end_publishes_without_degrading(world):
    p = Pipeline(world, narrator=LLMNarrative(narrative_complete(DelegatingClient())))
    p.run_day(world.days[60])
    assert p.stats["held"] == 0 and p.stats["degraded_narratives"] == 0 and p.stats["published"] > 0


def test_analysis_cache_budget_and_validation():
    db = connect()
    packet = {"instrument": "NQ", "horizon": "rth", "bias": "bearish", "conviction_label": "medium", "composite": -0.3, "regime": "goldilocks",
              "driver_items": [{"evidence_id": "ev_x", "driver": "real_yield", "contribution": -0.2, "numbers": [2.1]}]}
    h = FakeHttp('{"counter_summary": "Liquidity improves.", "counter_outweighs": true}', '{"counter_summary": "x", "counter_outweighs": "yes"}')
    svc = AnalysisService(AnthropicClient(api_key="k", http=h), db, max_calls=2)
    a = svc.counter_case(packet)
    assert a == {"counter_summary": "Liquidity improves.", "counter_outweighs": True}
    assert svc.counter_case(packet) == a and len(h.calls) == 1  # cached by input hash
    assert svc.counter_case(dict(packet, composite=-0.31)) is None  # non-boolean flag rejected
    assert svc.counter_case(dict(packet, composite=-0.32)) is None  # budget exhausted / no response
    off = AnalysisService(None, db)
    assert off.post_mortem({"numbers": [1]}) is None and off.fed_diff("a", "b") is None


def test_post_mortem_and_fed_diff_validation():
    db = connect()
    good = "The call was bearish. Real yields rose 0.4 percent. The window returned -0.35 percent. The pillar was right."
    h = FakeHttp(json.dumps({"post_mortem": good, "tags": ["data_surprise", "bogus"]}),
                 json.dumps({"post_mortem": "One sentence only.", "tags": []}),
                 json.dumps({"post_mortem": "A. B. C. D 9.9 percent.", "tags": []}),
                 '{"hawk_dove_delta": 4.2, "key_changes": ["a", "b", "c", "d", "e", "f"]}')
    svc = AnalysisService(AnthropicClient(api_key="k", http=h), db)
    pm = svc.post_mortem({"numbers": [0.4, 0.35], "k": 1})
    assert pm["tags"] == ["data_surprise"]
    assert svc.post_mortem({"numbers": [0.4], "k": 2}) is None  # too short
    assert svc.post_mortem({"numbers": [0.4], "k": 3}) is None  # number not in facts
    fd = svc.fed_diff("old", "new")
    assert fd["hawk_dove_delta"] == 1.0 and len(fd["key_changes"]) == 5


def test_adversarial_counter_lowers_conviction_deterministically(world):
    class Yes:
        model, available = "fake", True
        def complete_json(self, system, payload, required=()):
            return {"counter_summary": "Opposing drivers dominate.", "counter_outweighs": True}
    base, adv = Pipeline(world), Pipeline(world, analyst=AnalysisService(Yes(), connect()))
    for p in (base, adv):
        for d in world.days[70:75]:
            p.run_day(d)
    order = {"low": 0, "medium": 1, "high": 2}
    rb = {r["report_key"]: r for r in base.led.db.execute("SELECT * FROM bias_run")}
    changed = 0
    for r in adv.led.db.execute("SELECT * FROM bias_run"):
        b = rb[r["report_key"]]
        assert r["direction"] == b["direction"] and abs(r["composite"] - b["composite"]) < 1e-12  # LLM never moves the call
        assert order[r["label"]] <= order[b["label"]]
        changed += r["label"] != b["label"]
    assert changed > 0


def test_api_data_health_endpoint(run, world):
    db = connect()
    app = create_app(run.store, run.led, world.cal, data_db=db)
    out = {}
    body = b"".join(app({"PATH_INFO": "/v1/data/health", "QUERY_STRING": ""}, lambda s, h: out.update(status=s)))
    j = json.loads(body)
    assert out["status"].startswith("200") and j["data_quality"] == 0.5 and "UST_PAR_2YR" in j["series"]
