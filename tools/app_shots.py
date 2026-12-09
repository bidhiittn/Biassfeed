"""Headless Chromium screenshots of every app section at 390x844 (DPR 2) -> docs/screens/app_*.png.
Run: python tools/app_shots.py (builds the synthetic world once, ~30 s)."""
from __future__ import annotations

import threading
from pathlib import Path
from wsgiref.simple_server import WSGIRequestHandler, make_server

from playwright.sync_api import sync_playwright

from biasfeed.serve import make_app

OUT = Path(__file__).resolve().parents[1] / "docs" / "screens"
OUT.mkdir(parents=True, exist_ok=True)


class Quiet(WSGIRequestHandler):
    def log_message(self, *a):
        pass


def main() -> None:
    app, _ = make_app()
    srv = make_server("127.0.0.1", 0, app, handler_class=Quiet)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_port}"
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, has_touch=True, is_mobile=True).new_page()
        errs: list[str] = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.goto(base + "/")
        pg.wait_for_selector("#nav button", timeout=30000)
        pg.wait_for_timeout(600)

        def shot(name: str, full: bool = False) -> None:
            pg.wait_for_timeout(350)
            pg.screenshot(path=str(OUT / f"app_{name}.png"), full_page=full)

        def view(v: str) -> None:
            pg.click(f"#nav button[data-view={v}]")

        view("today"); shot("01_today")
        for i, a in enumerate(("ES", "NQ", "RTY", "GC"), 2):
            view(a); shot(f"{i:02d}_{a}_brief")
        view("NQ")
        for z in ("overnight", "rth", "daily", "weekly"):
            pg.click(f"[data-hz={z}]"); shot(f"06_NQ_{z}")
        pg.click("[data-hz=daily]")
        pg.evaluate("document.querySelectorAll('#app details').forEach(d => d.open = true)"); shot("07_NQ_daily_expanded", full=True)
        pg.click("[data-tab=track]"); shot("08_NQ_track_record", full=True)
        pg.click("[data-tab=brief]")
        pg.click("#db"); shot("09_date_picker")
        pg.keyboard.press("Escape")
        view("research"); shot("10_research", full=True)
        view("today"); pg.fill("#q", "NVDA"); shot("11_search_nvda")
        pg.goto(base + "/live.html"); pg.wait_for_timeout(900); shot("12_live_data", full=True)
        b.close()
    srv.shutdown()
    print("page errors:", errs)


if __name__ == "__main__":
    main()
