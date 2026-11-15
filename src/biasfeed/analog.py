"""Analog engine (file 03 J): k-NN on standardized driver vectors, past dates only (no look-ahead)."""
from __future__ import annotations

import datetime as dt
import math


class Analogs:
    def __init__(self, world):
        self.w = world
        self.vec = {d: [world.state[d].z[j] for j in world.drivers] for d in world.days}
        self._cache: dict = {}

    def neighbors(self, d: dt.date, k: int = 10, min_gap_days: int = 5) -> list[dt.date]:
        key = (d, k)
        if key in self._cache:
            return self._cache[key]
        v = self.vec[d]
        cand = [(math.dist(v, self.vec[p]), p) for p in self.w.days if p < d - dt.timedelta(days=min_gap_days)]
        out = [p for _, p in sorted(cand)[:k]]
        self._cache[key] = out
        return out

    def forward_stats(self, inst: str, d: dt.date, k: int = 10) -> dict | None:
        ns = self.neighbors(d, k)
        if len(ns) < 3:
            return None
        rets = [sum(self.w.rets[(inst, p)].values()) for p in ns]
        m = sum(rets) / len(rets)
        sd = math.sqrt(sum((r - m) ** 2 for r in rets) / (len(rets) - 1))
        return {"dates": [p.isoformat() for p in ns], "mean_ret": m, "dispersion": sd,
                "up_fraction": sum(r > 0 for r in rets) / len(rets)}
