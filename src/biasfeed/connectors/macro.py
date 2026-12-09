"""BLS, BEA and EIA connectors. Request/response shapes follow each agency's documented API but have NOT been
verified against the live endpoints from this sandbox (network blocked); first live run in a Codespace is the check.

Point-in-time rule: BLS/BEA/EIA do not expose vintages, so `realtime_start` is the FETCH date. History therefore
becomes visible only from the day it was first fetched (conservative, no look-ahead).
"""
from __future__ import annotations

import datetime as dt
import json
import re
import urllib.parse

from .base import Http, RawBatch

BLS_URL = "https://api.bls.gov/publicAPI/v2/timeseries/data/"
BEA_URL = "https://apps.bea.gov/api/data"
EIA_URL = "https://api.eia.gov/v2/petroleum/pri/spt/data/"

BLS_SERIES = {"CUUR0000SA0": "BLS_CPI_U_ALL", "LNS14000000": "BLS_UNRATE", "CES0000000001": "BLS_NFP_TOTAL"}
EIA_SERIES = {"RWTC": "EIA_WTI_SPOT", "RBRTE": "EIA_BRENT_SPOT"}
NEVER = "9999-12-31"


def _today() -> str:
    return dt.datetime.now(dt.UTC).date().isoformat()


def parse_bls(payload: bytes, today: str | None = None) -> list[dict]:
    doc = json.loads(payload)
    if doc.get("status") != "REQUEST_SUCCEEDED":
        raise ValueError("BLS: " + "; ".join(doc.get("message", []))[:120])
    rs, today = [], today or _today()
    for s in doc["Results"]["series"]:
        sid = BLS_SERIES.get(s["seriesID"], "BLS_" + s["seriesID"])
        for o in s["data"]:
            m = re.fullmatch(r"M(0[1-9]|1[0-2])", o.get("period", ""))
            if not m or o.get("value") in (None, "", "-"):
                continue  # skip annual averages (M13) and missing values
            rs.append({"series_id": sid, "obs_date": f"{o['year']}-{m.group(1)}-01", "value": float(o["value"]),
                       "realtime_start": today, "realtime_end": NEVER})
    return rs


def parse_bea_gdp(payload: bytes, today: str | None = None) -> list[dict]:
    doc = json.loads(payload)["BEAAPI"]
    if "Error" in doc.get("Results", {}) or "Error" in doc:
        err = doc.get("Results", {}).get("Error") or doc.get("Error")
        raise ValueError("BEA: " + str(err)[:120])
    today, rs = today or _today(), []
    for r in doc["Results"]["Data"]:
        if str(r.get("LineNumber")) != "1":  # T10101 line 1 = real GDP percent change
            continue
        m = re.fullmatch(r"(\d{4})Q([1-4])", r["TimePeriod"])
        v = str(r.get("DataValue", "")).replace(",", "")
        if not m or v in ("", "(NA)"):
            continue
        rs.append({"series_id": "BEA_GDP_REAL_QOQ_SAAR", "obs_date": f"{m.group(1)}-{(int(m.group(2)) - 1) * 3 + 1:02d}-01",
                   "value": float(v), "realtime_start": today, "realtime_end": NEVER})
    return rs


def parse_eia(payload: bytes) -> list[dict]:
    doc = json.loads(payload)
    if "error" in doc:
        raise ValueError("EIA: " + str(doc["error"])[:120])
    return [{"series_id": EIA_SERIES.get(r["series"], "EIA_" + r["series"]), "obs_date": r["period"], "value": float(r["value"]),
             "realtime_start": r["period"], "realtime_end": NEVER}
            for r in doc["response"]["data"] if r.get("value") not in (None, "")]


class _Keyed:
    def __init__(self, http: Http, key: str):
        self.http, self.key = http, key

    def mask(self, s: str) -> str:
        return s.replace(self.key, "***").replace(urllib.parse.quote(self.key), "***")


class BlsConnector(_Keyed):
    def fetch(self, start_year: int | None = None, end_year: int | None = None) -> RawBatch:
        y = dt.datetime.now(dt.UTC).year
        body = json.dumps({"seriesid": list(BLS_SERIES), "startyear": str(start_year or y - 2), "endyear": str(end_year or y),
                           "registrationkey": self.key}).encode()
        payload = self.http.post(BLS_URL, body, {"Content-Type": "application/json"})  # key stays in the body, never in a URL
        return RawBatch("bls", BLS_URL, dt.datetime.now(dt.UTC), payload, parse_bls(payload))


class BeaConnector(_Keyed):
    def fetch(self, years: str = "LAST5") -> RawBatch:
        q = {"UserID": self.key, "method": "GetData", "datasetname": "NIPA", "TableName": "T10101", "Frequency": "Q",
             "Year": years, "ResultFormat": "JSON"}
        url = BEA_URL + "?" + urllib.parse.urlencode(q)
        payload = self.http.get(url)
        return RawBatch("bea", self.mask(url), dt.datetime.now(dt.UTC), payload, parse_bea_gdp(payload))


class EiaConnector(_Keyed):
    def fetch(self, length: int = 120) -> RawBatch:
        q = [("api_key", self.key), ("frequency", "daily"), ("data[0]", "value"), ("sort[0][column]", "period"),
             ("sort[0][direction]", "desc"), ("length", str(length))] + [("facets[series][]", s) for s in EIA_SERIES]
        url = EIA_URL + "?" + urllib.parse.urlencode(q)
        payload = self.http.get(url)
        return RawBatch("eia", self.mask(url), dt.datetime.now(dt.UTC), payload, parse_eia(payload))
