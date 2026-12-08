"""T9 event-study grid: what did price do after comparable past events, including the path?

Returns are fractions. Entry = first close on/after the event date. The grid reports endpoint
statistics AND interim drawdown, because a high hit rate can hide a brutal path.
"""
from __future__ import annotations

import bisect
import datetime as dt
import statistics

HORIZONS = (1, 5, 10, 20, 40, 63, 126, 252)


def _entry_index(dates: list[dt.date], d: dt.date) -> int | None:
    i = bisect.bisect_left(dates, d)
    return i if i < len(dates) else None


def event_grid(dates: list[dt.date], closes: list[float], events: list[dt.date],
               horizons: tuple[int, ...] = HORIZONS) -> dict[int, dict]:
    if len(dates) != len(closes):
        raise ValueError("dates and closes must align")
    out: dict[int, dict] = {}
    for h in horizons:
        rets: list[float] = []
        dds: list[float] = []
        recov: list[int] = []
        unrec = 0
        for ev in events:
            i = _entry_index(dates, ev)
            if i is None or i + h >= len(closes):
                continue  # incomplete window: excluded, never padded
            entry = closes[i]
            path = closes[i: i + h + 1]
            rets.append(closes[i + h] / entry - 1.0)
            trough_k = min(range(len(path)), key=path.__getitem__)
            dds.append(min(0.0, path[trough_k] / entry - 1.0))
            if path[trough_k] >= entry:
                recov.append(0)
            else:
                k = next((j for j in range(i + trough_k + 1, len(closes)) if closes[j] >= entry), None)
                if k is None:
                    unrec += 1
                else:
                    recov.append(k - i)
        n = len(rets)
        if n == 0:
            out[h] = {"n": 0, "warnings": ["no_events"]}
            continue
        hit = sum(r > 0 for r in rets) / n
        worst_dd = min(dds)
        warns = []
        if n < 20:
            warns.append("small_sample")
        if hit >= 0.8 and worst_dd <= -0.10:
            warns.append("path_risk")
        out[h] = {
            "n": n, "mean": statistics.fmean(rets), "median": statistics.median(rets), "hit_rate": hit,
            "worst_endpoint": min(rets), "worst_interim_drawdown": worst_dd,
            "median_recovery_sessions": statistics.median(recov) if recov else None,
            "unrecovered": unrec, "warnings": warns,
        }
    return out
