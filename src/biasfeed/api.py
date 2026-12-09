"""REST API (file 02 s5) as a dependency-free WSGI app. ETag caching. Serves web/ for the client."""
from __future__ import annotations

import hashlib
import json
import mimetypes
import threading
from pathlib import Path
from urllib.parse import parse_qs

from . import evaluation as EV
from . import instruments
from .cmecal import SessionCalendar
from .export import build_payload
from .ledger import Ledger
from .store import ReportStore

WEB = Path(__file__).resolve().parents[2] / "web"


def create_app(store: ReportStore, ledger: Ledger, cal: SessionCalendar | None = None, web_dir: Path = WEB, data_db=None, meta: dict | None = None, research_db=None, map_service=None, live=None):
    cal = cal or SessionCalendar()
    msvc = [map_service]  # built lazily on the first /v1/map request when not injected
    lock = threading.Lock()  # one shared SQLite connection per store: serialize request handling

    def reports(q):
        rows = store.db.execute(
            "SELECT content_json FROM report WHERE json_extract(content_json,'$.instrument')=? AND json_extract(content_json,'$.horizon')=? "
            "AND json_extract(content_json,'$.trade_date')=? ORDER BY seq", (q["instrument"], q["horizon"], q["date"])).fetchall()
        return [json.loads(r[0]) for r in rows]

    def route(path: str, q: dict, method: str = "GET", body: bytes = b""):
        import datetime as dt
        if path == "/v1/live/snapshot":
            return (200, live.snapshot()) if live is not None else (404, {"error": "live refresher not attached"})
        if path.startswith("/v1/map/"):
            from .macro_core.service import MapService
            if msvc[0] is None:
                msvc[0] = MapService()
            m = msvc[0]
            csv = lambda k: [x for x in q.get(k, "").split(",") if x] or None  # noqa: E731
            sel = dict(markets=csv("markets"), tickers=csv("tickers"), horizon=q.get("horizon", "Daily"), lens=q.get("lens", "AllMacro"),
                       asof=dt.datetime.fromisoformat(q["asof"]) if q.get("asof") else None)
            try:
                if path == "/v1/map/bootstrap":
                    return 200, m.bootstrap()
                if path == "/v1/map/scores":
                    return 200, m.scores(**sel)
                if path == "/v1/map/country":
                    if not q.get("iso3"):
                        return 400, {"error": "iso3 is required"}
                    return 200, m.country(q["iso3"], **sel)
                if path == "/v1/map/notices":
                    return 200, m.notices(q.get("category"), int(q.get("min_severity", 1)))
                if path == "/v1/map/regime":
                    return 200, m.regime()
            except KeyError as ex:
                return 404, {"error": f"unknown {ex.args[0]}"}
            except ValueError as ex:  # bad horizon / lens / datetime
                return 400, {"error": str(ex)[:120]}
            return 404, {"error": "not found"}
        if path == "/v1/bootstrap":
            return 200, build_payload(store, ledger, dt.datetime.now(dt.timezone.utc), meta=meta, research_db=research_db)
        if path in ("/v1/research", "/v1/research/audit"):
            if research_db is None:
                return 404, {"error": "no research store attached"}
            from .export import ASSET_NAMES, research_block
            blk = research_block(research_db, dt.datetime.now(dt.timezone.utc))
            if path.endswith("audit"):
                return 200, blk["audit"]
            ac = q.get("asset_class")
            if ac not in ASSET_NAMES:
                return 400, {"error": "asset_class must be one of " + ",".join(ASSET_NAMES)}
            return 200, blk["reports"][ac]
        if path == "/v1/search":
            return 200, {"query": q.get("q", ""), "results": instruments.search(q.get("q", ""))}
        if path == "/v1/coverage-requests":
            if method == "POST":
                import re
                try:
                    sym = str(json.loads(body or b"{}").get("symbol", "")).strip().upper()
                except ValueError:
                    return 400, {"error": "invalid JSON"}
                if not re.fullmatch(r"[A-Z0-9.=^-]{1,12}", sym):
                    return 400, {"error": "invalid symbol"}
                r = instruments.resolve(sym)
                n = ledger.request_coverage(sym, r["status"], dt.datetime.now(dt.timezone.utc).isoformat())
                return 200, {"symbol": sym, "status": r["status"], "requests": n}
            return 200, ledger.coverage_requests()
        if path == "/v1/health":
            n = store.db.execute("SELECT COUNT(*) FROM report").fetchone()[0]
            return 200, {"status": "ok", "reports": n, "chain_ok": store.verify_chain(), "kill_switch": ledger.flag("kill_switch") == "1"}
        if path in ("/v1/reports", "/v1/reports/versions"):
            if not all(k in q for k in ("instrument", "horizon", "date")):
                return 400, {"error": "instrument, horizon and date are required"}
            vs = reports(q)
            if not vs:
                return 404, {"error": "no report", "market_open": cal.is_open(__import__("datetime").date.fromisoformat(q["date"]))}
            return 200, (vs if path.endswith("versions") else vs[-1])
        if path == "/v1/data/health":
            if data_db is None:
                return 404, {"error": "no data store attached"}
            from .ingest import data_quality, health
            h = health(data_db, dt.datetime.now(dt.timezone.utc))
            logs = [dict(zip(("source", "ts", "ok", "n_rows", "error"), r)) for r in
                    data_db.execute("SELECT source,ts,ok,n_rows,error FROM ingest_log ORDER BY id DESC LIMIT 20")]
            return 200, {"series": h, "data_quality": data_quality(h), "recent_ingest": logs}
        if path == "/v1/dates":
            rows = store.db.execute(
                "SELECT json_extract(content_json,'$.trade_date'), json_extract(content_json,'$.bias') FROM report WHERE "
                "json_extract(content_json,'$.instrument')=? AND json_extract(content_json,'$.horizon')=? ORDER BY seq",
                (q.get("instrument", "NQ"), q.get("horizon", "overnight"))).fetchall()
            return 200, {d: b for d, b in rows}
        if path == "/v1/calendar":
            d = dt.date.fromisoformat(q["date"])
            i = cal.info(d)
            return 200, {"date": q["date"], "is_open": i.is_open, "early_close": i.early_close.isoformat() if i.early_close else None,
                         "note": i.note, "provenance": i.provenance}
        if path == "/v1/trackrecord":
            rows = ledger.final_rows()
            tr = EV.track_record(rows, q.get("instrument"), q.get("horizon"))
            tr["calibration"] = EV.calibration_metrics([r for r in rows if (not q.get("instrument") or r["instrument"] == q["instrument"])])
            return 200, tr
        if path == "/v1/overview":
            out = {}
            for i in ("ES", "NQ", "RTY", "GC"):
                for h in ("overnight", "rth", "daily", "weekly"):
                    r = store.db.execute(
                        "SELECT content_json FROM report WHERE json_extract(content_json,'$.instrument')=? AND "
                        "json_extract(content_json,'$.horizon')=? ORDER BY seq DESC LIMIT 1", (i, h)).fetchone()
                    if r:
                        c = json.loads(r[0])
                        out[f"{i}.{h}"] = {"bias": c["bias"], "label": c["conviction"]["label"], "date": c["trade_date"]}
            return 200, out
        return 404, {"error": "not found"}

    def app(environ, start_response):
        path = environ.get("PATH_INFO", "/")
        q = {k: v[0] for k, v in parse_qs(environ.get("QUERY_STRING", "")).items()}
        if path.startswith("/v1/"):
            try:
                length = int(environ.get("CONTENT_LENGTH") or 0)
                raw = environ["wsgi.input"].read(min(length, 4096)) if length and "wsgi.input" in environ else b""
                with lock:
                    code, body = route(path, q, environ.get("REQUEST_METHOD", "GET"), raw)
            except Exception as ex:  # never leak internals
                code, body = 500, {"error": type(ex).__name__}
            data = json.dumps(body, default=str, separators=(",", ":")).encode()
            etag = '"' + hashlib.sha256(data).hexdigest()[:16] + '"'
            if environ.get("HTTP_IF_NONE_MATCH") == etag and code == 200:
                start_response("304 Not Modified", [("ETag", etag)])
                return [b""]
            start_response(f"{code} {'OK' if code == 200 else 'ERR'}", [("Content-Type", "application/json"), ("ETag", etag),
                                                                          ("Cache-Control", "no-cache")])
            return [data]
        f = (web_dir / ("index.html" if path in ("/", "") else path.lstrip("/"))).resolve()
        if web_dir.resolve() in f.parents and f.is_file():
            start_response("200 OK", [("Content-Type", mimetypes.guess_type(f.name)[0] or "application/octet-stream")])
            return [f.read_bytes()]
        start_response("404 Not Found", [("Content-Type", "text/plain")])
        return [b"not found"]

    return app
