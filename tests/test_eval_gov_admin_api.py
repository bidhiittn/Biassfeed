import datetime as dt
import json
import random

import pytest

from biasfeed import consistency, governance, schedule
from biasfeed import evaluation as EV
from biasfeed.admin import Admin
from biasfeed.api import create_app
from biasfeed.calibration import Isotonic
from biasfeed.cmecal import SessionCalendar
from biasfeed.store import ReportStore
from biasfeed.triage import Narrative, may_move_conviction, triage


def call(app, path, qs="", headers=None):
    out = {}
    def sr(status, hdrs):
        out["status"], out["headers"] = status, dict(hdrs)
    env = {"PATH_INFO": path, "QUERY_STRING": qs, **(headers or {})}
    body = b"".join(app(env, sr))
    return out["status"], out["headers"], body


def test_isotonic_monotone_and_bounded():
    iso = Isotonic().fit([1, 2, 3, 4, 5, 6], [0, 1, 0, 1, 1, 1])
    ps = [iso.predict(x) for x in range(8)]
    assert ps == sorted(ps) and 0.01 <= min(ps) and max(ps) <= 0.99
    assert iso.predict(2) == pytest.approx(0.5) and iso.predict(100) == pytest.approx(0.99)
    with pytest.raises(ValueError):
        Isotonic().predict(1)


def test_track_record_metrics_sane(run):
    rows = run.led.final_rows()
    tr = EV.track_record(rows)
    o = tr["overall"]
    assert o["n_all"] == len(rows) and o["n"] + o["neutral_n"] == o["n_all"]
    lo, hi = o["sign_ci"]
    assert lo <= o["sign_accuracy"] <= hi
    assert 0.25 <= EV.neutral_rate(rows) <= 0.60
    assert set(tr["by_label"]) <= {"low", "medium", "high"}
    # no filtering of misses: every graded final report is counted
    assert sum(v["n_all"] for v in tr["by_horizon"].values()) == len(rows)


def test_honesty_checks(run):
    rows = run.led.final_rows()
    assert EV.shuffled_label_hit_rate(rows, trials=30) == pytest.approx(0.5, abs=0.05)
    p = EV.permutation_pvalue(rows, 300)
    assert p is not None and 0 < p <= 1
    bb = EV.block_bootstrap_mean([r for r in rows if r["direction"] != "neutral"], lambda r: r["signed_std"], B=100)
    assert bb["n_blocks"] > 5 and bb["ci"][0] <= bb["mean"] <= bb["ci"][1]


def test_baselines_run(world, run):
    b = EV.baseline_hit_rates(world, run.led.final_rows()[:400], world.cfg)
    assert set(b) == {"always_long", "prior_day", "momentum_5d", "coin_flip", "rates_only"} and b["coin_flip"]["n"] > 0


def test_promotion_rejects_noise_and_short_shadow():
    rng = random.Random(1)
    def rows(sc):
        out = []
        for i in range(300):
            hit = rng.random() < 0.6
            out.append({"instrument": "ES", "horizon": "rth", "window_start": str(i), "p_correct": sc(hit), "grade": "hit" if hit else "miss",
                        "direction": "bullish", "week": f"w{i // 5}", "regime": "goldilocks"})
        return out
    champ = rows(lambda h: 0.6)
    same = [dict(r) for r in champ]
    assert not governance.promotion_check(champ, same, shadow_days=90)["passed"]  # no improvement
    assert "shadow period" in " ".join(governance.promotion_check(champ, same, shadow_days=10)["reasons"])
    better = [dict(r, p_correct=0.85 if r["grade"] == "hit" else 0.35) for r in champ]  # informative (cheats on outcomes)
    res = governance.promotion_check(champ, better, shadow_days=90)
    assert res["brier_gain"] > res["se"] > 0


def test_drift_helpers():
    assert governance.cusum_alarm([0.3] * 30) and not governance.cusum_alarm([0.0, 0.05] * 30)
    rng = random.Random(2)
    a = [rng.gauss(0, 1) for _ in range(500)]
    assert governance.psi(a, a) < 0.05 and governance.psi(a, [x + 3 for x in a]) > 0.5


def test_consistency_rules():
    top = lambda *n: {k: 1.0 - i * 0.1 for i, k in enumerate(n)}
    flags = consistency.consistency_report({
        "NQ": {"direction": "bearish", "contributions": top("real_yield", "usd")}, "ES": {"direction": "bearish", "contributions": top("real_yield")},
        "RTY": {"direction": "bullish", "contributions": top("real_yield", "usd")}})
    assert flags and flags[0]["rule"].startswith("divergent")
    ok = consistency.consistency_report({"GC": {"direction": "bullish", "contributions": top("real_yield")},
                                         "NQ": {"direction": "bullish", "contributions": top("real_yield")}})
    assert ok == []
    bad = consistency.consistency_report({"GC": {"direction": "bullish", "contributions": top("geopolitics_systemic")},
                                          "NQ": {"direction": "bullish", "contributions": top("liquidity")}})
    assert bad[0]["action"] == "manual_review"
    assert consistency.bias_vs_return_correlation([1, -1, 1, -1], [2, -2, 1, -1]) > 0.9


def test_triage_gate():
    real = Narrative("x", True, True, False, False, True)
    assert triage(real) == "systemic" and may_move_conviction("systemic", real)
    stale = Narrative("y", True, True, True, True, False)
    assert triage(stale) == "false_alarm"
    assert triage(Narrative("z", False, True, False, False, True)) == "false_alarm"


def test_admin_override_and_log(run):
    key = run.store.db.execute("SELECT json_extract(content_json,'$.instrument'), json_extract(content_json,'$.horizon'),"
                               " json_extract(content_json,'$.window.start') FROM report WHERE json_extract(content_json,'$.version')=1 LIMIT 1").fetchone()
    store, led = ReportStore(), type(run.led)()
    adm = Admin(run.store, run.led)
    with pytest.raises(ValueError):
        adm.override(*key, 1, user="op", reason_code="nope", note="x")
    new = adm.override(*key, 1, user="op", reason_code="event_risk", note="CPI morning", new_bias="neutral", new_label="low")
    assert new["operator_adjusted"] and new["version"] == 2 and run.store.verify_chain()
    assert adm.overrides()[-1]["reason"].startswith("event_risk") and store and led


def test_schedule_rhythm_and_dst():
    cal = SessionCalendar()
    names = lambda d: [j.name for j in schedule.jobs_for_date(cal, d)]
    sun = names(dt.date(2026, 9, 20))
    assert sun[:2] == ["weekly_refresh", "weekly_engine_run"] and "overnight_publish" in sun
    wed = schedule.jobs_for_date(cal, dt.date(2026, 9, 23), (dt.time(8, 30),))
    assert [j.name for j in wed][:5] == ["refresh_overnight_data", "pre_release_snapshots", "event_capture", "rth_evidence_cutoff", "rth_publish"]
    assert any(j.name == "overnight_publish" for j in wed) and not any(j.name == "weekly_grade" for j in wed)
    assert any(j.name == "weekly_grade" for j in schedule.jobs_for_date(cal, dt.date(2026, 9, 25)))
    assert not any(j.name == "overnight_publish" for j in schedule.jobs_for_date(cal, dt.date(2026, 9, 25)))  # Friday: Sunday handles Monday
    assert names(dt.date(2026, 11, 26)) == [] and names(dt.date(2026, 4, 3)) == []  # Thanksgiving, Good Friday
    assert any(j.name == "weekly_grade" for j in schedule.jobs_for_date(cal, dt.date(2026, 4, 2)))  # Thursday before Good Friday
    early = {j.name: j.ts for j in schedule.jobs_for_date(cal, dt.date(2026, 11, 27))}
    assert early["rth_close"].hour == 13
    # DST: same wall-clock job maps to a different UTC hour across the transition
    a = [j for j in schedule.jobs_for_date(cal, dt.date(2026, 3, 6)) if j.name == "rth_publish"][0].ts_utc.hour
    b = [j for j in schedule.jobs_for_date(cal, dt.date(2026, 3, 9)) if j.name == "rth_publish"][0].ts_utc.hour
    assert (a, b) == (14, 13)


def test_api_endpoints_and_etag(run, world):
    app = create_app(run.store, run.led, world.cal, web_dir=run.__class__.__module__ and __import__("pathlib").Path("/nonexistent"))
    st, _, body = call(app, "/v1/health")
    h = json.loads(body)
    assert st.startswith("200") and h["chain_ok"] and h["reports"] > 0
    d = world.days[40].isoformat()
    st, hd, body = call(app, "/v1/reports", f"instrument=NQ&horizon=overnight&date={d}")
    rep = json.loads(body)
    assert st.startswith("200") and rep["instrument"] == "NQ" and rep["hash"]
    st304, _, _ = call(app, "/v1/reports", f"instrument=NQ&horizon=overnight&date={d}", {"HTTP_IF_NONE_MATCH": hd["ETag"]})
    assert st304.startswith("304")
    assert call(app, "/v1/reports", "instrument=NQ")[0].startswith("400")
    assert call(app, "/v1/reports", "instrument=NQ&horizon=rth&date=2024-01-06")[0].startswith("404")
    vs = json.loads(call(app, "/v1/reports/versions", f"instrument=NQ&horizon=daily&date={d}")[2])
    assert [v["version"] for v in vs] == sorted(v["version"] for v in vs)
    assert json.loads(call(app, "/v1/trackrecord", "instrument=NQ")[2])["overall"]["n_all"] > 0
    assert json.loads(call(app, "/v1/overview")[2])["NQ.rth"]["bias"]
    assert len(json.loads(call(app, "/v1/dates", "instrument=ES&horizon=rth")[2])) > 10
    assert json.loads(call(app, "/v1/calendar", "date=2026-11-26")[2])["is_open"] is False
    assert call(app, "/v1/nope")[0].startswith("404")
