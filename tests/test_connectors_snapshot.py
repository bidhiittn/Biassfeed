import datetime as dt
import json

from biasfeed import snapshot as S
from biasfeed.connectors.base import UrllibHttp  # noqa: F401
from biasfeed.connectors.sources import (
    FredConnector,
    NYFedSofrConnector,
    TreasuryConnector,
    parse_fred,
    parse_treasury_csv,
)


class Fake:
    def __init__(self, body: bytes):
        self.body, self.urls = body, []

    def get(self, url, headers=None):
        self.urls.append(url)
        return self.body


FRED = json.dumps({"observations": [
    {"realtime_start": "2026-09-22", "realtime_end": "9999-12-31", "date": "2026-09-21", "value": "4.10"},
    {"realtime_start": "2026-09-22", "realtime_end": "9999-12-31", "date": "2026-09-20", "value": "."}]}).encode()
UST = b'\xef\xbb\xbfDate,"1 Mo","2 Yr","10 Yr"\n09/22/2026,4.30,3.90,\n09/21/2026,4.31,3.88,4.12\n'
NYF = json.dumps({"refRates": [{"effectiveDate": "2026-09-21", "type": "SOFR", "percentRate": 4.31}]}).encode()


def test_parsers_and_vintage_fields():
    rows = parse_fred(FRED, "DGS10")
    assert len(rows) == 1 and rows[0]["realtime_start"] == "2026-09-22" and rows[0]["value"] == 4.10
    t = parse_treasury_csv(UST)
    assert {r["series_id"] for r in t} == {"UST_PAR_1MO", "UST_PAR_2YR", "UST_PAR_10YR"} and len(t) == 5
    assert t[0]["obs_date"] == "2026-09-22"


def test_connectors_hide_key_and_hash_payload():
    b = FredConnector(Fake(FRED), "SECRETKEY").fetch("DGS10", dt.date(2026, 9, 1), dt.date(2026, 9, 1))
    assert "SECRETKEY" not in b.url and len(b.raw_hash) == 64 and b.rows
    assert TreasuryConnector(Fake(UST)).fetch(2026).rows and NYFedSofrConnector(Fake(NYF)).fetch(1).rows[0]["value"] == 4.31


def test_snapshot_schedule_cadence():
    ev = dt.datetime(2026, 9, 23, 8, 30, tzinfo=dt.UTC)
    ts = S.snapshot_times(ev)
    assert ts == sorted(ts) and ts[0] == ev - dt.timedelta(minutes=60) and ts[-1] == ev + dt.timedelta(minutes=5)
    assert len([t for t in ts if t < ev - dt.timedelta(minutes=5)]) == 11  # 5-min cadence
    assert len([t for t in ts if t >= ev - dt.timedelta(minutes=5)]) == 11  # 60-s cadence


def test_run_due_idempotent_and_consensus_asof_no_lookahead():
    db = S.connect()
    ev = dt.datetime(2026, 9, 23, 8, 30, tzinfo=dt.UTC)
    sched, done, calls = S.snapshot_times(ev), set(), []
    fetch = lambda: calls.append(1) or {"us2y": 3.9, "es": 5500.0}
    now = ev - dt.timedelta(minutes=30)
    n1 = S.run_due(db, now, sched, fetch, "test", done)
    assert S.run_due(db, now, sched, fetch, "test", done) == 0 and n1 == len(calls) > 0
    S.record_consensus(db, "CPI", ev - dt.timedelta(hours=2), 0.3, 0.2, 0.4, 40, "test")
    S.record_consensus(db, "CPI", ev + dt.timedelta(minutes=1), 0.9, None, None, None, "test")  # captured after release
    assert S.consensus_asof(db, "CPI", ev) == 0.3
    assert S.consensus_asof(db, "CPI", ev - dt.timedelta(hours=3)) is None
