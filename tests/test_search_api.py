import datetime as dt
import io
import json
import urllib.error  # noqa: F401
from pathlib import Path

from biasfeed import instruments as I
from biasfeed.api import create_app
from biasfeed.export import build_payload


def call(app, path, qs="", method="GET", body=b""):
    out = {}
    env = {"PATH_INFO": path, "QUERY_STRING": qs, "REQUEST_METHOD": method, "CONTENT_LENGTH": str(len(body)), "wsgi.input": io.BytesIO(body)}
    data = b"".join(app(env, lambda s, h: out.update(status=s)))
    return out["status"], json.loads(data) if data[:1] in (b"{", b"[") else data


def test_registry_is_consistent():
    syms = [i.symbol for i in I.REGISTRY]
    assert len(syms) == len(set(syms)) and set(I.COVERED) <= set(syms)
    for i in I.REGISTRY:
        assert (i.proxy is None) == (i.relation is None)
        assert i.proxy is None or i.proxy in I.COVERED
        assert i.relation is None or i.relation in I.REL_TEXT


def test_search_ranking_and_resolution():
    assert I.search("spy")[0]["symbol"] == "SPY" and I.search("SPY")[0]["status"] == "derived"
    assert I.search("gold")[0]["symbol"] == "GC"  # alias beats name-substring matches
    assert [r["symbol"] for r in I.search("nq")][0] == "NQ" and I.search("es")[0]["symbol"] == "ES"
    assert I.search("") == [] and I.search("zzzzzz") == []
    q = {r["symbol"]: r for r in I.search("qqq")}
    assert q["QQQ"]["target"] == "NQ" and q["QQQ"]["status"] == "derived"
    assert I.resolve("NVDA")["status"] == "indicative" and I.resolve("CL")["status"] == "not_covered" and I.resolve("NOPE")["status"] == "not_covered"
    assert I.resolve("ES")["status"] == "covered" and len(I.search("s", limit=3)) == 3


def test_inverse_flips_and_leveraged_keeps_direction():
    assert I.proxy_bias("bullish", I.resolve("SQQQ")["relation"]) == "bearish"
    assert I.proxy_bias("bearish", "inverse") == "bullish" and I.proxy_bias("neutral", "inverse") == "neutral"
    assert I.proxy_bias("bullish", I.resolve("TQQQ")["relation"]) == "bullish"
    assert "inverse" in I.resolve("SQQQ")["note"]


def test_api_search_bootstrap_and_coverage_requests(run, world):
    app = create_app(run.store, run.led, world.cal, web_dir=Path("/nonexistent"), meta={"k": 1})
    st, r = call(app, "/v1/search", "q=sqqq")
    assert st.startswith("200") and r["results"][0]["symbol"] == "SQQQ" and r["results"][0]["target"] == "NQ"
    st, b = call(app, "/v1/bootstrap")
    assert st.startswith("200") and b["meta"]["k"] == 1 and b["registry"] and "NQ|rth" in b["dates"] and b["track"]["ALL"]["overall"]["n_all"] > 0
    assert all(dt.datetime.fromisoformat(r["prep"]) <= dt.datetime.now(dt.timezone.utc) for r in b["reports"])
    st, r = call(app, "/v1/coverage-requests", method="POST", body=b'{"symbol": "cl"}')
    assert st.startswith("200") and r == {"symbol": "CL", "status": "not_covered", "requests": 1}
    assert call(app, "/v1/coverage-requests", method="POST", body=b'{"symbol": "cl"}')[1]["requests"] == 2
    for bad in (b'{"symbol": "a b"}', b'{"symbol": ""}', b"not json", b'{"symbol": "waytoolongsymbol1"}', b'{"symbol": "<x>"}'):
        assert call(app, "/v1/coverage-requests", method="POST", body=bad)[0].startswith("400"), bad
    assert call(app, "/v1/coverage-requests", method="POST", body=b'{"symbol": "BRK.B"}')[0].startswith("200")
    st, lst = call(app, "/v1/coverage-requests")
    assert lst[0]["symbol"] == "CL" and lst[0]["n"] == 2 and {x["symbol"] for x in lst} == {"CL", "BRK.B"}


def test_payload_hides_unpublished_reports(run):
    early = dt.datetime(2024, 2, 1, tzinfo=dt.timezone.utc)
    p = build_payload(run.store, run.led, early)
    assert all(dt.datetime.fromisoformat(r["prep"]) <= early for r in p["reports"])


def test_port_opens_immediately_and_warming_page_hands_over():
    import threading
    import urllib.request

    from biasfeed import serve
    gate = threading.Event()

    def slow_builder(days):
        gate.wait(5)
        return serve.make_app(days)

    server, holder, t = serve.start(0, builder=slow_builder, days=5)  # port 0: any free port, bound before the build finishes
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    page = urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=5).read()
    assert b"warming up" in page and b"refresh" in page
    try:
        urllib.request.urlopen(f"http://127.0.0.1:{port}/v1/health", timeout=5)
        raise AssertionError("expected 503 while warming")
    except urllib.error.HTTPError as ex:
        assert ex.code == 503 and ex.headers["Retry-After"] == "2"
    gate.set()
    t.join(60)
    assert holder.inner is not None
    assert json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/v1/health", timeout=5).read())["status"] == "ok"
    assert b"BiasFeed" in urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=5).read()
    server.shutdown()


def test_serve_build_is_anchored_to_today():
    from biasfeed import serve
    w, p = serve.build(days=6)
    assert p.stats["published"] > 50 and p.stats["held"] == 0 and p.store.verify_chain()
    assert w.days[-1] >= dt.date.today() and max(r for r in p.store.db.execute("SELECT MAX(json_extract(content_json,'$.trade_date')) FROM report").fetchone()) >= (dt.date.today() - dt.timedelta(days=4)).isoformat()


def test_devcontainer_autostarts_and_opens_preview():
    root = Path(__file__).resolve().parents[1]
    dc = json.loads((root / ".devcontainer" / "devcontainer.json").read_text())
    assert 8000 in dc["forwardPorts"] and dc["portsAttributes"]["8000"]["onAutoForward"] == "openPreview"
    assert "dev_start.sh" in dc["postAttachCommand"] and "dev_start.sh" in dc["postStartCommand"] and (root / "scripts" / "dev_start.sh").exists()
    assert "pip install" in dc["updateContentCommand"] and "restarting" in (root / "scripts" / "dev_start.sh").read_text()
    assert "folderOpen" in (root / ".vscode" / "tasks.json").read_text()
