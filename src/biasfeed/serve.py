"""Run API + client on synthetic data (dates anchored to today): python -m biasfeed.serve [port]
The port opens IMMEDIATELY (Codespaces forwards it and opens the preview at once); a self-refreshing 'warming up' page is served
while the synthetic history builds in a background thread, then the full app takes over. Binds 0.0.0.0 for Codespaces forwarding."""
from __future__ import annotations

import datetime as dt
import sys
import threading
from collections.abc import Callable
from socketserver import ThreadingMixIn
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer, make_server

from .api import create_app
from .cmecal import NY
from .pipeline import Pipeline
from .snapshot import connect
from .synth import SynthWorld
from .synth_research import seed_research

WARMING = (b"<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
           b"<meta http-equiv=refresh content=2><title>BiasFeed</title>"
           b"<body style='font:16px system-ui;display:grid;place-items:center;min-height:80vh;text-align:center;color:#17202e'>"
           b"<div><h2>BiasFeed is warming up</h2><p>Building today's synthetic reports. This page refreshes automatically.</p></div>")


class Threaded(ThreadingMixIn, WSGIServer):
    daemon_threads = True
    allow_reuse_address = True


class Quiet(WSGIRequestHandler):
    def log_message(self, *a):  # keep the Codespaces terminal readable
        pass


class SwappableApp:
    """WSGI app that answers 'warming' until the real app is installed."""

    def __init__(self):
        self.inner = None

    def __call__(self, environ, start_response):
        if self.inner is not None:
            return self.inner(environ, start_response)
        if environ.get("PATH_INFO", "").startswith("/v1/"):
            start_response("503 Service Unavailable", [("Content-Type", "application/json"), ("Retry-After", "2")])
            return [b'{"status":"warming"}']
        start_response("200 OK", [("Content-Type", "text/html; charset=utf-8"), ("Cache-Control", "no-store")])
        return [WARMING]


def build(days: int = 45):
    today = dt.datetime.now(NY).date()
    w = SynthWorld(start=today - dt.timedelta(days=170), end=today + dt.timedelta(days=10), seed=21)
    p = Pipeline(w)
    past = [d for d in w.days if d <= today]
    from .llm_gemini import narrator_from_env
    llm = narrator_from_env()
    if llm is None or len(past) < 2:
        p.run_period(past[-days], past[-1])
    else:  # history uses the deterministic template (fast, free); only the newest day is written by the LLM
        p.run_period(past[-days], past[-2])
        p.narr = llm
        p.run_period(past[-1], past[-1])  # validator failures or provider errors fall back to the template per report
        print(f"LLM narrator active: {p.stats['degraded_narratives']} degraded to template", flush=True)
    p.grade_due(dt.datetime.now(NY))
    rdb = connect()
    seed_research(rdb, today)
    p.research_db = rdb
    return w, p


def make_app(days: int = 45):
    import os
    from pathlib import Path

    from .live import KEYS, LiveRefresher
    from .macro_core.service import MapService
    w, p = build(days)
    live_on = os.environ.get("BIASFEED_LIVE") == "1" or any(os.environ.get(k) for k in KEYS.values())
    if live_on:  # persistent store so history survives restarts; keys are read from the environment only
        Path("data").mkdir(exist_ok=True)
    live = LiveRefresher(connect("data/live.db" if live_on else ":memory:"))
    if live_on:
        live.start()
        print("live data refresher started", flush=True)
    app = create_app(p.store, p.led, w.cal, meta={"engine": w.cfg["engine_version"], "live_synthetic": True}, research_db=p.research_db,
                     data_db=live.db, live=live, map_service=MapService(live=live))
    return app, p


def start(port: int = 8000, builder: Callable = make_app, days: int = 45):
    """Bind now, build in the background. Returns (server, holder, thread)."""
    holder = SwappableApp()
    server = make_server("0.0.0.0", port, holder, server_class=Threaded, handler_class=Quiet)  # noqa: S104

    def work():
        app, p = builder(days)
        holder.inner = app
        print(f"ready: {p.stats['published']} synthetic reports", flush=True)

    t = threading.Thread(target=work, daemon=True, name="biasfeed-build")
    t.start()
    return server, holder, t


def main(port: int = 8000, days: int = 45) -> None:
    server, _, _ = start(port, days=days)
    print(f"listening on :{port} (warming up...). open http://localhost:{port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 8000)
