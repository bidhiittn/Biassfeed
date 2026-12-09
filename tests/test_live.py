"""Connector parsers and the LiveRefresher on FAKE http. Payload shapes follow the agencies' documented formats;
they are not recordings of live responses (sandbox network is blocked), so live verification is still pending."""
import datetime as dt
import json

import pytest

from biasfeed.connectors import macro as M
from biasfeed.live import KEYS, LiveRefresher
from biasfeed.snapshot import connect

BLS = {"status": "REQUEST_SUCCEEDED", "message": [], "Results": {"series": [
    {"seriesID": "LNS14000000", "data": [{"year": "2026", "period": "M10", "value": "4.3"}, {"year": "2026", "period": "M13", "value": "4.1"},
                                          {"year": "2026", "period": "M09", "value": "-"}]},
    {"seriesID": "CUUR0000SA0", "data": [{"year": "2026", "period": "M10", "value": "324.8"}]}]}}
BEA = {"BEAAPI": {"Results": {"Data": [{"LineNumber": "1", "TimePeriod": "2026Q2", "DataValue": "3.1"},
                                        {"LineNumber": "2", "TimePeriod": "2026Q2", "DataValue": "9.9"},
                                        {"LineNumber": "1", "TimePeriod": "2026Q3", "DataValue": "(NA)"}]}}}
EIA = {"response": {"data": [{"period": "2026-12-04", "series": "RWTC", "value": "58.2"}, {"period": "2026-12-04", "series": "RBRTE", "value": ""}]}}
FRED = {"observations": [{"realtime_start": "2026-12-08", "realtime_end": "2026-12-08", "date": "2026-12-05", "value": "4.11"},
                         {"realtime_start": "2026-12-08", "realtime_end": "2026-12-08", "date": "2026-12-04", "value": "."}]}
TSY = "Date,2 Yr,10 Yr,30 Yr\n12/05/2026,3.60,4.10,4.70\n"
SOFR = {"refRates": [{"effectiveDate": "2026-12-05", "percentRate": 3.88}]}
KEYVALS = {"FRED_API_KEY": "fredsecret123", "BLS_API_KEY": "blssecret456", "BEA_API_KEY": "beasecret789", "EIA_API_KEY": "eiasecret000"}


class FakeHttp:
    def __init__(self, fail: tuple[str, ...] = ()):
        self.urls, self.fail = [], fail

    def get(self, url, headers=None):
        self.urls.append(url)
        if any(f in url for f in self.fail):
            raise OSError("boom")
        if "stlouisfed" in url:
            return json.dumps(FRED).encode()
        if "treasury.gov" in url:
            return TSY.encode()
        if "newyorkfed" in url:
            return json.dumps(SOFR).encode()
        if "bea.gov" in url:
            return json.dumps(BEA).encode()
        if "eia.gov" in url:
            return json.dumps(EIA).encode()
        raise AssertionError(url)

    def post(self, url, body, headers=None):
        self.urls.append(url)
        assert b"blssecret456" in body and "blssecret456" not in url  # key only in the POST body
        return json.dumps(BLS).encode()


def test_parsers():
    r = M.parse_bls(json.dumps(BLS).encode(), today="2026-12-09")
    assert {(x["series_id"], x["obs_date"], x["value"]) for x in r} == {("BLS_UNRATE", "2026-10-01", 4.3), ("BLS_CPI_U_ALL", "2026-10-01", 324.8)}
    assert all(x["realtime_start"] == "2026-12-09" for x in r)          # no vintages: knowable from fetch date only
    g = M.parse_bea_gdp(json.dumps(BEA).encode(), today="2026-12-09")
    assert g == [{"series_id": "BEA_GDP_REAL_QOQ_SAAR", "obs_date": "2026-04-01", "value": 3.1, "realtime_start": "2026-12-09", "realtime_end": "9999-12-31"}]
    e = M.parse_eia(json.dumps(EIA).encode())
    assert [x["series_id"] for x in e] == ["EIA_WTI_SPOT"] and e[0]["value"] == 58.2


def test_parser_errors_are_explicit():
    with pytest.raises(ValueError, match="BLS"):
        M.parse_bls(json.dumps({"status": "REQUEST_NOT_PROCESSED", "message": ["bad key"]}).encode())
    with pytest.raises(ValueError, match="BEA"):
        M.parse_bea_gdp(json.dumps({"BEAAPI": {"Results": {"Error": {"APIErrorDescription": "invalid UserID"}}}}).encode())
    with pytest.raises(ValueError, match="EIA"):
        M.parse_eia(json.dumps({"error": "invalid api_key"}).encode())


def test_refresh_with_keys_ingests_and_never_leaks_keys():
    http = FakeHttp()
    live = LiveRefresher(connect(), http, env=KEYVALS, now=lambda: dt.datetime(2026, 12, 9, 15, tzinfo=dt.UTC))
    st = live.refresh_once()
    assert all(v["ok"] for v in st.values()), st
    snap = live.snapshot()
    ids = {s["id"] for s in snap["series"]}
    assert {"DGS10", "UST_PAR_10YR", "SOFR", "BLS_UNRATE", "BEA_GDP_REAL_QOQ_SAAR", "EIA_WTI_SPOT"} <= ids and snap["live"]
    assert live.latest("DGS10") == ("2026-12-05", 4.11)                 # "." placeholder skipped, not zero-filled
    assert snap["keys_present"] == dict.fromkeys(KEYS, True)
    dump = json.dumps(snap) + json.dumps([tuple(r) for r in live.db.execute("SELECT url FROM raw_payload")]) + \
        json.dumps([tuple(r) for r in live.db.execute("SELECT * FROM ingest_log")])
    assert not any(v in dump for v in KEYVALS.values())               # stored URLs and logs are masked


def test_missing_keys_are_skipped_and_failures_isolated():
    http = FakeHttp(fail=("treasury.gov",))
    live = LiveRefresher(connect(), http, env={}, now=lambda: dt.datetime(2026, 12, 9, 15, tzinfo=dt.UTC))
    st = live.refresh_once()
    assert st["treasury_par"]["ok"] is False and st["nyfed_sofr"]["ok"] is True       # one failure does not stop the rest
    assert "no FRED_API_KEY" in st["fred"]["error"] and not any(k.startswith("fred:") for k in st if ":" in k)
    snap = live.snapshot()
    assert snap["keys_present"]["bea"] is False and {s["id"] for s in snap["series"]} == {"SOFR"}
    assert live.latest("DGS10") is None


def test_api_route_and_map_live_block():
    from biasfeed.api import create_app
    from biasfeed.ledger import Ledger
    from biasfeed.macro_core.service import MapService
    from biasfeed.store import ReportStore
    live = LiveRefresher(connect(), FakeHttp(), env=KEYVALS, now=lambda: dt.datetime(2026, 12, 9, 15, tzinfo=dt.UTC))
    live.refresh_once()
    svc = MapService(live=live, now_fn=lambda: dt.datetime(2026, 12, 9, 15, tzinfo=dt.UTC))
    usa, fra = svc.country("USA"), svc.country("FRA")
    assert usa["live_macro"]["live"] and {x["id"] for x in usa["live_macro"]["series"]} >= {"BLS_UNRATE", "EIA_WTI_SPOT"}
    assert "live_macro" not in fra
    app = create_app(ReportStore(), Ledger(), live=live)
    from wsgiref.util import setup_testing_defaults
    env = {"PATH_INFO": "/v1/live/snapshot", "REQUEST_METHOD": "GET", "QUERY_STRING": ""}
    setup_testing_defaults(env)
    out = {}
    body = json.loads(b"".join(app(env, lambda s, h: out.update(s=s))))
    assert out["s"].startswith("200") and body["live"]
