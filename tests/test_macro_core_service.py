import datetime as dt
import json
import re
from wsgiref.util import setup_testing_defaults

import pytest

from biasfeed.api import create_app
from biasfeed.ledger import Ledger
from biasfeed.macro_core import synth_map as SM
from biasfeed.macro_core.config import load_map_config
from biasfeed.macro_core.panel import validate_narrative
from biasfeed.macro_core.regime import AXES, classify
from biasfeed.macro_core.service import MapService
from biasfeed.macro_core.store import MapStore, event_from_dict, event_to_dict
from biasfeed.macro_core.types import Horizon
from biasfeed.store import ReportStore

NOW = dt.datetime(2026, 12, 8, 14, tzinfo=dt.UTC)
CFG = load_map_config()


@pytest.fixture(scope="module")
def svc():
    return MapService(cfg=CFG, now_fn=lambda: NOW)


def test_config_shapes():
    assert len(CFG.universe) == 89 and len(CFG.regimes["rules"]) == 16
    for i in CFG.universe.values():
        assert sum(g.weight for g in i.geo_exposure) == pytest.approx(1.0, abs=1e-3)
        assert all(g.iso3 in CFG.countries for g in i.geo_exposure)
    assert {e["type"] for e in CFG.edges} >= {"trade", "energy", "financial", "fx_funding", "sanctions", "supply_chain", "cyber"}
    assert all(e["a"] in CFG.countries and e["b"] in CFG.countries for e in CFG.edges)
    assert len(CFG.lenses) == 7 and {v["default_theme"] for v in CFG.lenses.values()} == {"A", "B", "C"}


def test_synthetic_events_labeled_sourced_and_deterministic():
    ev = SM.build_events(NOW)
    assert len(ev) == 146 and all(e.title.startswith("[SYNTHETIC]") and e.synthetic and e.sources for e in ev)
    assert all(s.url.startswith("synthetic://") for e in ev for s in e.sources)
    assert [e.id for e in ev] == [e.id for e in SM.build_events(NOW)]
    assert all(e.direction == 0 for e in ev if e.t_event > NOW)
    assert SM.macro_snapshot("FRA") is not None and SM.macro_snapshot("BRB") is None


def test_regime_rules_first_match_and_unknown():
    full = lambda **k: {a: 0.0 for a in AXES} | k  # noqa: E731
    assert classify(full(growth=-1, inflation=1), CFG)["name"] == "Stagflation"
    assert classify(full(liquidity=-1, policy=1), CFG)["name"] == "Liquidity Crunch"
    assert classify(full(growth=1, inflation=-1), CFG)["name"] == "Goldilocks"
    assert classify(full(geopolitics=2, growth=-1, inflation=1), CFG)["name"] == "Geopolitical Shock"   # earlier rule wins
    assert classify(full(credit=1, liquidity=-1), CFG)["name"] == "Systemic Stress"
    assert classify(full(), CFG)["name"] == "Neutral / Transition"
    assert classify({a: None for a in AXES}, CFG)["name"] == "Insufficient data"
    partial = classify({"growth": 1.0, "inflation": None, "policy": None, "liquidity": None, "credit": None, "geopolitics": None}, CFG)
    assert partial["name"] == "Insufficient data" and partial["bands"]["inflation"] == "unknown"


def test_selection_rules(svc):
    d = svc.resolve_selection()
    assert d["default_basket"] and d["mode"] == "default_basket" and len(d["assets"]) == 9
    t = svc.resolve_selection(["stock"])
    assert t["mode"] == "top_liquid" and len(t["assets"]) == 25 and all(a.market.value == "stock" for a in t["assets"])
    e = svc.resolve_selection(["stock"], ["NQ", "nvda", "ZZZZ"])      # explicit tickers beat markets
    assert e["mode"] == "explicit" and {a.ticker for a in e["assets"]} >= {"NQ"} and "ZZZZ" in e["unresolved"]
    assert svc.resolve_selection(None, ["ZZZZ"])["default_basket"]    # nothing resolvable -> flagged basket


def test_scores_payload_and_determinism(svc):
    a, b = svc.scores(), svc.scores()
    assert a["snapshot_id"] == b["snapshot_id"] and a["selection"]["chip"] == "Showing default liquid-majors basket"
    assert a["scores"] == b["scores"] and a["theme"] == "C" and a["synthetic"] and "SYNTHETIC" in a["label"]
    assert all(0 <= v[0] <= 100 and -1 <= v[1] <= 1 for v in a["scores"].values())
    assert set(a["scores"]) <= set(a["covered"])            # nothing scored outside coverage
    assert svc.scores(lens="EnergyCommodities")["theme"] == "B" and svc.scores(markets=["stock"])["selection"]["chip"] is None
    assert svc.scores(tickers=["EWZ"])["snapshot_id"] != a["snapshot_id"]
    with pytest.raises(ValueError):
        svc.scores(horizon="Hourly")


def test_panel_grounding_and_validator(svc):
    p = svc.country("USA")
    assert p["header"]["name"] == "United States" and p["header"]["has_data"] and p["sources"]
    assert validate_narrative(p["narrative"]["text"], p) == []
    assert "synthetic" in p["narrative"]["text"].lower() and p["synthetic"] and p["confidence"]["badge"] == "low"
    assert sum(d["share"] for d in p["top_drivers"]) <= 1.0 + 1e-6
    assert all("not a prediction" in s["kind"] for s in p["scenarios"])
    bad = p["narrative"]["text"]
    assert "advice_language" in validate_narrative(bad + " You should buy now.", p)
    assert any(f.startswith("ungrounded_number") for f in validate_narrative(bad + " Impact will reach 93.", p))
    assert "dangling_citation" in validate_narrative(bad + " See [99].", p)
    assert all(int(c) <= len(p["sources"]) for c in re.findall(r"\[(\d+)\]", bad))


def test_spillover_only_region_still_labeled_synthetic(svc):
    p = svc.country("XHRM")
    assert p["synthetic"] and p["confidence"]["badge"] == "low" and "synthetic" in p["narrative"]["text"].lower()


def test_country_without_data_says_no_data(svc):
    p = svc.country("BRB")
    assert p["status"] == "no data" and p["header"]["has_data"] is False and p["header"]["impact"] is None
    assert validate_narrative(p["narrative"]["text"], p) == []
    with pytest.raises(KeyError):
        svc.country("QQQ")


def test_notices_and_bootstrap(svc):
    n = svc.notices()
    assert n["total"] > 0 and all(1 <= r["severity"] <= 5 for r in n["notices"])
    assert all(r["category"] == "Cyber" for r in svc.notices(category="Cyber")["notices"])
    assert all(r["severity"] >= 4 for r in svc.notices(min_severity=4)["notices"])
    b = svc.bootstrap()
    assert len(b["instruments"]) == 89 and b["synthetic"] and len(b["countries"]) == 258
    assert [i["rank"] for i in sorted(b["instruments"], key=lambda i: i["rank"])][:2] == [1, 2]


def test_store_round_trip(svc):
    ev = SM.build_events(NOW)[:5]
    assert event_from_dict(json.loads(json.dumps(event_to_dict(ev[0])))) == ev[0]
    st = MapStore()
    st.put_events(ev)
    assert {e.id for e in st.events()} == {e.id for e in ev}
    assert [e.t_event for e in st.events()] == sorted(e.t_event for e in ev)
    s = svc.scores()
    snap = svc.store.snapshot(s["snapshot_id"])
    assert snap["scores"]["USA"]["impact"] == pytest.approx(s["scores"]["USA"][0], abs=0.01) and snap["regime"]["name"]
    assert snap["meta"]["synthetic"] and svc.store.history("USA", Horizon.DAILY)


def _get(app, path):
    env = {"PATH_INFO": path.split("?")[0], "QUERY_STRING": path.partition("?")[2], "REQUEST_METHOD": "GET"}
    setup_testing_defaults(env)
    out = {}
    body = app(env, lambda status, hdrs: out.update(status=status))
    return int(out["status"].split()[0]), json.loads(b"".join(body))


def test_api_routes(svc):
    app = create_app(ReportStore(), Ledger(), map_service=svc)
    assert _get(app, "/v1/map/bootstrap")[0] == 200
    code, s = _get(app, "/v1/map/scores?horizon=RTH&lens=Cyber&markets=future")
    assert code == 200 and s["horizon"] == "RTH" and s["theme"] == "A"
    code, p = _get(app, "/v1/map/country?iso3=JPN&tickers=ES,NQ")
    assert code == 200 and p["header"]["iso3"] == "JPN"
    assert _get(app, "/v1/map/country")[0] == 400 and _get(app, "/v1/map/country?iso3=ZZZ")[0] == 404
    assert _get(app, "/v1/map/scores?horizon=bad")[0] == 400
    assert _get(app, "/v1/map/notices?category=CB")[0] == 200 and _get(app, "/v1/map/regime")[0] == 200
    assert _get(app, "/v1/map/nope")[0] == 404
