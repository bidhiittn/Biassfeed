"""FRED/ALFRED, Treasury par yield curve, NY Fed SOFR. Vintage-aware: realtime_start/end kept, never overwritten."""
from __future__ import annotations

import csv
import datetime as dt
import io
import json

from .base import Http, RawBatch

FRED_URL = "https://api.stlouisfed.org/fred/series/observations"
TREASURY_URL = (
    "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/"
    "{year}/all?type={kind}&field_tdr_date_value={year}&page&_format=csv"
)
TREASURY_KINDS = {"par": ("daily_treasury_yield_curve", "UST_PAR_"), "real": ("daily_treasury_real_yield_curve", "UST_REAL_")}
NYFED_SOFR_URL = "https://markets.newyorkfed.org/api/rates/secured/sofr/last/{n}.json"


def parse_fred(payload: bytes, series_id: str) -> list[dict]:
    rows = []
    for o in json.loads(payload)["observations"]:
        if o["value"] in (".", ""):
            continue
        rows.append({"series_id": series_id, "obs_date": o["date"], "value": float(o["value"]),
                     "realtime_start": o["realtime_start"], "realtime_end": o["realtime_end"]})
    return rows


def parse_treasury_csv(payload: bytes, prefix: str = "UST_PAR_") -> list[dict]:
    rows = []
    for rec in csv.DictReader(io.StringIO(payload.decode("utf-8-sig"))):
        d = dt.datetime.strptime(rec["Date"], "%m/%d/%Y").date().isoformat()
        for tenor, v in rec.items():
            if tenor == "Date" or not v:
                continue
            rows.append({"series_id": f"{prefix}{tenor.replace(' ', '').upper()}", "obs_date": d,
                         "value": float(v), "realtime_start": d, "realtime_end": "9999-12-31"})
    return rows


def parse_nyfed_sofr(payload: bytes) -> list[dict]:
    return [{"series_id": "SOFR", "obs_date": r["effectiveDate"], "value": float(r["percentRate"]),
             "realtime_start": r["effectiveDate"], "realtime_end": "9999-12-31"}
            for r in json.loads(payload)["refRates"]]


class FredConnector:
    def __init__(self, http: Http, api_key: str):
        self.http, self.key = http, api_key

    def fetch(self, series_id: str, since: dt.date, realtime_start: dt.date | None = None) -> RawBatch:
        url = (f"{FRED_URL}?series_id={series_id}&api_key={self.key}&file_type=json&observation_start={since}"
               + (f"&realtime_start={realtime_start}&realtime_end=9999-12-31" if realtime_start else ""))
        payload = self.http.get(url)
        return RawBatch("fred", url.replace(self.key, "***"), dt.datetime.now(dt.UTC), payload,
                        parse_fred(payload, series_id))


class TreasuryConnector:
    def __init__(self, http: Http):
        self.http = http

    def fetch(self, year: int, kind: str = "par") -> RawBatch:
        typ, prefix = TREASURY_KINDS[kind]
        url = TREASURY_URL.format(year=year, kind=typ)
        payload = self.http.get(url)
        return RawBatch(f"treasury_{kind}", url, dt.datetime.now(dt.UTC), payload, parse_treasury_csv(payload, prefix))


class NYFedSofrConnector:
    def __init__(self, http: Http):
        self.http = http

    def fetch(self, n: int = 5) -> RawBatch:
        url = NYFED_SOFR_URL.format(n=n)
        payload = self.http.get(url)
        return RawBatch("nyfed_sofr", url, dt.datetime.now(dt.UTC), payload, parse_nyfed_sofr(payload))
