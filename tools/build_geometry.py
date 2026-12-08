"""Builds web/data/world.json from Natural Earth (public domain) via the npm `world-atlas` 50m TopoJSON.

Dev-only: needs node + `npm i world-atlas topojson-client` in /tmp/geo and `pip install pycountry`.
Output: per country iso3/iso2/name, centroid, bbox and simplified rings quantized to 0.01 degrees,
plus chokepoint marker points. Countries too small for 50m simply have no polygon (map shows no shape).
Run: python tools/build_geometry.py
"""
from __future__ import annotations

import json
import math
import subprocess
from pathlib import Path

import pycountry

OUT = Path(__file__).resolve().parents[1] / "web" / "data" / "world.json"
TOL = 0.06  # degrees, Douglas-Peucker
CHOKE = {"XHRM": ("Strait of Hormuz", 56.5, 26.5), "XSUZ": ("Suez Canal", 32.5, 30.5), "XMAL": ("Strait of Malacca", 101.5, 2.5),
         "XPAN": ("Panama Canal", -79.7, 9.1), "XBAB": ("Bab-el-Mandeb", 43.3, 12.6), "XBOS": ("Bosporus", 29.0, 41.1),
         "XTWN": ("Taiwan Strait", 119.5, 24.5), "XCGH": ("Cape of Good Hope", 18.5, -34.4)}
NODE = r"""
const topo=require('topojson-client'),w=require('world-atlas/countries-50m.json');
console.log(JSON.stringify(topo.feature(w,w.objects.countries)));
"""


def dp(pts: list[list[float]], tol: float) -> list[list[float]]:
    if len(pts) < 5:
        return pts
    if pts[0] == pts[-1]:  # closed ring: split at the farthest vertex so the chord is not degenerate
        i = max(range(1, len(pts) - 1), key=lambda k: (pts[k][0] - pts[0][0]) ** 2 + (pts[k][1] - pts[0][1]) ** 2)
        return dp(pts[: i + 1], tol)[:-1] + dp(pts[i:], tol)
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        a, b = stack.pop()
        (x1, y1), (x2, y2) = pts[a], pts[b]
        dx, dy = x2 - x1, y2 - y1
        n = math.hypot(dx, dy) or 1e-12
        best, bi = 0.0, -1
        for i in range(a + 1, b):
            d = abs(dy * (pts[i][0] - x1) - dx * (pts[i][1] - y1)) / n
            if d > best:
                best, bi = d, i
        if best > tol and bi > 0:
            keep[bi] = True
            stack += [(a, bi), (bi, b)]
    return [p for p, k in zip(pts, keep) if k]


def unwrap(ring):
    out, off = [list(ring[0])], 0.0
    for (x0, _), (x1, y1) in zip(ring, ring[1:]):
        d = x1 - x0
        off += -360.0 if d > 180 else 360.0 if d < -180 else 0.0
        out.append([x1 + off, y1])
    return out


def clip_x(ring, edge, keep_le):
    """Sutherland-Hodgman against the vertical line x=edge (keep x<=edge or x>=edge)."""
    inside = (lambda p: p[0] <= edge) if keep_le else (lambda p: p[0] >= edge)
    res = []
    for a, b in zip(ring, ring[1:] + ring[:1]):
        if inside(a):
            res.append(a)
        if inside(a) != inside(b):
            t = (edge - a[0]) / (b[0] - a[0])
            res.append([edge, a[1] + t * (b[1] - a[1])])
    return res


def split_antimeridian(ring):
    """Rings that cross +-180 come out as continuous lon; clip them back into [-180,180] as 1-2 rings."""
    u = unwrap(ring[:-1] if ring[0] == ring[-1] else ring)
    xs = [p[0] for p in u]
    if min(xs) >= -180 and max(xs) <= 180:
        return [u + [u[0]]]
    parts = []
    for shift in (0.0, -360.0, 360.0):
        sh = [[x + shift, y] for x, y in u]
        c = clip_x(clip_x(sh, 180.0, True), -180.0, False)
        if len(c) >= 3:
            parts.append(c + [c[0]])
    return parts


def ring_area_centroid(r):
    a = cx = cy = 0.0
    for (x1, y1), (x2, y2) in zip(r, r[1:]):
        c = x1 * y2 - x2 * y1
        a += c
        cx += (x1 + x2) * c
        cy += (y1 + y2) * c
    if abs(a) < 1e-12:
        return 0.0, r[0][0], r[0][1]
    return a / 2, cx / (3 * a), cy / (3 * a)


def main() -> None:
    gj = json.loads(subprocess.check_output(["node", "-e", NODE], cwd="/tmp/geo"))
    by_num = {int(c.numeric): c for c in pycountry.countries}
    out, skipped = [], []
    for f in gj["features"]:
        try:
            c = by_num[int(f["id"])]
        except (KeyError, TypeError, ValueError):
            skipped.append(f["properties"].get("name"))
            continue
        g = f["geometry"]
        polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
        rings, best = [], (0.0, 0.0, 0.0)
        for poly in polys:
            for ri, ring0 in enumerate(poly):
                for ring in split_antimeridian(ring0):
                    s = dp(ring, TOL)
                    if len(s) < 4:
                        continue
                    rings.append([[round(x * 100) for x in p] for p in s])  # integer hundredths of a degree
                    if ri == 0:
                        ar, cx, cy = ring_area_centroid(s)
                        if abs(ar) > abs(best[0]):
                            best = (ar, cx, cy)
        if not rings:
            continue
        out.append({"iso3": c.alpha_3, "iso2": c.alpha_2, "name": c.name, "c": [round(best[1], 2), round(best[2], 2)], "r": rings})
    doc = {"source": "Natural Earth 50m via world-atlas (public domain)", "scale": 100, "countries": out,
           "points": [{"iso3": k, "name": n, "c": [lon, lat]} for k, (n, lon, lat) in CHOKE.items()]}
    OUT.write_text(json.dumps(doc, separators=(",", ":")))
    print(len(out), "countries;", OUT.stat().st_size // 1024, "KB; skipped (no ISO numeric):", skipped)


if __name__ == "__main__":
    main()
