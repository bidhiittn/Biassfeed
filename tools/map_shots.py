"""Headless Chromium verification of web/map.html at 390x844: screenshots + measured frame times.
Run: python tools/map_shots.py   (needs `pip install playwright` and a Chromium; software GL, so timings are pessimistic)."""
from __future__ import annotations

import json
import statistics
import sys
import threading
from pathlib import Path
from wsgiref.simple_server import WSGIRequestHandler, make_server

from playwright.sync_api import sync_playwright

from biasfeed.api import create_app
from biasfeed.ledger import Ledger
from biasfeed.macro_core.service import MapService
from biasfeed.store import ReportStore

OUT = Path(__file__).resolve().parents[1] / "docs" / "screens"
OUT.mkdir(parents=True, exist_ok=True)


class Quiet(WSGIRequestHandler):
    def log_message(self, *a):
        pass


def stats(xs):
    xs = sorted(xs)
    return {"n": len(xs), "median": round(statistics.median(xs), 2), "p95": round(xs[int(.95 * (len(xs) - 1))], 2), "max": round(xs[-1], 2)} if xs else {}


def main() -> int:
    app = create_app(ReportStore(), Ledger(), map_service=MapService())
    srv = make_server("127.0.0.1", 0, app, handler_class=Quiet)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_port}"
    res: dict = {}
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, has_touch=True, is_mobile=True)
        pg = ctx.new_page()
        errs: list[str] = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
        pg.goto(base + "/map.html")
        pg.wait_for_selector("html[data-ready='1']", timeout=20000)
        pg.wait_for_timeout(900)
        for th in "ABC":
            pg.evaluate(f"window.__map.S.theme='{th}'")
            pg.click("#tabs button[data-s=theme]"); pg.click(f"[data-t={th}]"); pg.click("#sh-x"); pg.wait_for_timeout(500)
            pg.screenshot(path=str(OUT / f"map_theme_{th}.png"))
        pg.click("#tabs button[data-s=theme]"); pg.click("[data-t=auto]"); pg.click("#sh-x")
        # country panel: pan to the USA, then tap it via a real touch (exercises hit-test)
        pg.evaluate("window.__map.locate('USA')"); pg.wait_for_timeout(300)
        pos = pg.evaluate("""() => { const m = window.__map; const c = m.byIso['USA'].cp; return [c[0]*m.V.k + m.V.tx, c[1]*m.V.k + m.V.ty]; }""")
        hit = pg.evaluate(f"window.__map.hit({pos[0]}, {pos[1]})")
        pg.touchscreen.tap(pos[0], pos[1]); pg.wait_for_selector("#panel.open", timeout=5000); pg.wait_for_timeout(900)
        res["tap_hit"] = hit
        pg.screenshot(path=str(OUT / "map_country_panel.png"))
        pg.click("#p-x"); pg.wait_for_timeout(300)
        pg.click("#tabs button[data-s=assets]"); pg.fill("#q", "nv"); pg.wait_for_timeout(300)
        pg.screenshot(path=str(OUT / "map_assets_sheet.png"))
        pg.click("#sh-x")
        # Mercator + direction
        pg.evaluate("window.__map.S.proj='mercator'"); pg.click("#tabs button[data-s=view]"); pg.click("[data-p=mercator]"); pg.click("#sh-x"); pg.wait_for_timeout(500)
        pg.screenshot(path=str(OUT / "map_mercator.png"))
        pg.click("#tabs button[data-s=view]"); pg.click("[data-p=robinson]"); pg.click("#sh-x"); pg.wait_for_timeout(300)
        # frame timing: zoom in, then 60 drag moves with the mouse (pointer events)
        pg.evaluate("window.__map.perf.frames.length=0; window.__map.perf.draw.length=0; window.__map.perf.long=0")
        pg.mouse.move(200, 400)
        for _ in range(3):
            pg.mouse.wheel(0, -300); pg.wait_for_timeout(60)
        pg.mouse.move(200, 400); pg.mouse.down()
        for i in range(90):
            pg.mouse.move(200 + (i % 45) * 3 * (1 if i < 45 else -1), 400 + (i % 30) * (1 if i < 45 else -1)); pg.wait_for_timeout(8)
        pg.mouse.up(); pg.wait_for_timeout(700)
        perf = pg.evaluate("({frames: window.__map.perf.frames, draw: window.__map.perf.draw, long: window.__map.perf.long})")
        res["raf_interval_ms"] = stats(perf["frames"]); res["draw_ms"] = stats(perf["draw"]); res["frames_over_33ms"] = perf["long"]
        # additional sections: lens variants, direction mode, notices, a no-data region, Strait of Hormuz chokepoint
        pg.evaluate("window.__map.V.k = 2.2; window.__map.locate('SAU')"); pg.wait_for_timeout(200)
        for lens in ("EnergyCommodities", "Cyber", "Geopolitical"):
            pg.click("#tabs button[data-s=lens]"); pg.click(f"[data-l={lens}]"); pg.click("#sh-x"); pg.wait_for_timeout(900)
            pg.screenshot(path=str(OUT / f"map_lens_{lens}.png"))
        pg.click("#tabs button[data-s=lens]"); pg.click("[data-l=AllMacro]"); pg.click("#sh-x"); pg.wait_for_timeout(600)
        pg.click("#tabs button[data-s=view]"); pg.check("#o-dir"); pg.click("#sh-x"); pg.wait_for_timeout(500)
        pg.screenshot(path=str(OUT / "map_direction_mode.png"))
        pg.click("#tabs button[data-s=view]"); pg.uncheck("#o-dir"); pg.click("#sh-x")
        pg.click("#bell"); pg.wait_for_timeout(600); pg.screenshot(path=str(OUT / "map_notices.png")); pg.click("#sh-x")
        pg.evaluate("window.__map.locate('KEN'); window.__map.selectCountry('KEN')"); pg.wait_for_selector("#panel.open"); pg.wait_for_timeout(700)
        pg.screenshot(path=str(OUT / "map_no_data_region.png")); pg.click("#p-x")
        pg.evaluate("window.__map.locate('XHRM'); window.__map.selectCountry('XHRM')"); pg.wait_for_selector("#panel.open"); pg.wait_for_timeout(700)
        pg.screenshot(path=str(OUT / "map_chokepoint_hormuz.png")); pg.click("#p-x")
        pg.click("#tabs button[data-s=assets]"); pg.click("[data-m=future]"); pg.wait_for_timeout(500)
        pg.screenshot(path=str(OUT / "map_assets_futures.png"))
        res["console_errors"] = errs
        b.close()
    srv.shutdown()
    (OUT / "map_perf.json").write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
