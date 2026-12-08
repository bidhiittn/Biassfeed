import json
from pathlib import Path

from biasfeed.macro_core.config import load_map_config

WEB = Path(__file__).resolve().parents[1] / "web"


def test_world_geometry_is_valid_and_matches_config():
    w = json.loads((WEB / "data" / "world.json").read_text())
    cfg = load_map_config()
    assert len(w["countries"]) >= 200 and w["scale"] == 100
    for c in w["countries"]:
        assert c["iso3"] in cfg.countries and len(c["iso2"]) == 2 and c["r"]
        for ring in c["r"]:
            assert len(ring) >= 4
            assert all(-18000 <= x <= 18000 and -9000 <= y <= 9000 for x, y in ring), c["iso3"]  # no antimeridian overshoot
    assert {p["iso3"] for p in w["points"]} == {k for k, v in cfg.countries.items() if v["kind"] == "chokepoint"}
    for k in ("USA", "CHN", "RUS", "FJI", "JPN", "DEU", "BRA", "IND"):
        assert any(c["iso3"] == k for c in w["countries"])


def test_map_page_wiring_and_labels():
    html = (WEB / "map.html").read_text()
    js = (WEB / "map.js").read_text()
    assert "map.js" in html and "viewport-fit=cover" in html and "SYNTHETIC" in html
    assert "/v1/map/scores" in js and "/v1/map/country" in js and "Path2D" in js and "not a price forecast" in html
    idx = (WEB / "index.html").read_text()
    assert 'href="map.html"' in idx
