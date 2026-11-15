"""Track record, baselines, block bootstrap and honesty checks (file 08). Operates on Ledger.final_rows()."""
from __future__ import annotations

import math
import random
from collections import defaultdict
from collections.abc import Callable, Sequence

from . import grading as G


def _dir(rows):
    return [r for r in rows if r["direction"] != "neutral"]


def summarize(rows: Sequence) -> dict:
    """Directional calls drive sign accuracy; neutral calls are graded separately (hit = stayed inside the band)."""
    directional = [r for r in rows if r["direction"] != "neutral"]
    neutral = [r for r in rows if r["direction"] == "neutral"]
    h = G.hit_rates([r["grade"] for r in directional])
    h["n_all"] = len(rows)
    h["neutral_n"] = len(neutral)
    h["neutral_hit_rate"] = (sum(r["grade"] == "hit" for r in neutral) / len(neutral)) if neutral else None
    ss = [r["signed_std"] for r in rows if r["signed_std"] is not None]
    mean = sum(ss) / len(ss) if ss else None
    sd = math.sqrt(sum((x - mean) ** 2 for x in ss) / (len(ss) - 1)) if len(ss) > 2 else None
    h.update({"avg_signed_std": mean, "ir": (mean / sd) if sd else None})
    return h


def group(rows: Sequence, keyfn: Callable) -> dict:
    g = defaultdict(list)
    for r in rows:
        g[keyfn(r)].append(r)
    return {k: summarize(v) for k, v in sorted(g.items(), key=lambda kv: str(kv[0]))}


def track_record(rows: Sequence, instrument: str | None = None, horizon: str | None = None) -> dict:
    rs = [r for r in rows if (not instrument or r["instrument"] == instrument) and (not horizon or r["horizon"] == horizon)]
    return {"overall": summarize(rs), "by_label": group(rs, lambda r: r["label"]), "by_horizon": group(rs, lambda r: r["horizon"]),
            "by_regime": group(rs, lambda r: r["regime"]), "by_event_day": group(rs, lambda r: bool(r["event_day"])),
            "by_direction": group(rs, lambda r: r["direction"]), "label_distribution": group_counts(rs, "label")}


def group_counts(rows, field):
    out = defaultdict(int)
    for r in rows:
        out[r[field]] += 1
    return dict(out)


def calibration_metrics(rows: Sequence) -> dict | None:
    rs = [r for r in rows if r["p_correct"] is not None and r["grade"] in ("hit", "miss") and r["direction"] != "neutral"]
    if len(rs) < 20:
        return None
    p = [r["p_correct"] for r in rs]
    y = [int(r["grade"] == "hit") for r in rs]
    climo = sum(y) / len(y)
    return {"n": len(rs), "brier": G.brier(p, y), "log_loss": G.log_loss(p, y), "ece": G.ece(p, y), "reliability": G.reliability(p, y, 5),
            "skill_vs_coinflip": G.relative_skill(G.brier(p, y), 0.25), "skill_vs_climatology": G.relative_skill(G.brier(p, y), G.brier([climo] * len(y), y))}


def block_bootstrap_mean(rows: Sequence, value: Callable, B: int = 400, seed: int = 1) -> dict:
    """Resample whole weeks (overlap-aware). Returns mean, 95% CI and effective sample size (distinct weeks)."""
    blocks = defaultdict(list)
    for r in rows:
        v = value(r)
        if v is not None:
            blocks[r["week"]].append(v)
    keys = list(blocks)
    if len(keys) < 5:
        return {"mean": None, "ci": None, "n_blocks": len(keys)}
    rng = random.Random(seed)
    means = []
    for _ in range(B):
        s = [x for k in (rng.choice(keys) for _ in keys) for x in blocks[k]]
        means.append(sum(s) / len(s))
    means.sort()
    allv = [x for k in keys for x in blocks[k]]
    return {"mean": sum(allv) / len(allv), "ci": (means[int(0.025 * B)], means[int(0.975 * B) - 1]), "n_blocks": len(keys)}


def shuffled_label_hit_rate(rows: Sequence, trials: int = 100, seed: int = 3, eps: float = 0.25) -> float:
    """Sanity: permute realized standardized returns across calls (within horizon), re-grade; sign accuracy must be ~50%."""
    rs = [r for r in rows if r["direction"] != "neutral"]
    by_h = defaultdict(list)
    for i, r in enumerate(rs):
        by_h[r["horizon"]].append(i)
    z = [r["ret"] / r["implied"] for r in rs]
    rng, acc = random.Random(seed), 0.0
    for _ in range(trials):
        zz = list(z)
        for idx in by_h.values():
            vals = [z[i] for i in idx]
            rng.shuffle(vals)
            for i, v in zip(idx, vals):
                zz[i] = v
        gs = [G.grade(r["direction"], v, 1.0, eps) for r, v in zip(rs, zz)]
        h, m = gs.count("hit"), gs.count("miss")
        acc += h / (h + m) if h + m else 0.5
    return acc / trials


def permutation_pvalue(rows: Sequence, trials: int = 2000, seed: int = 5) -> float | None:
    """P(sign accuracy this high | calls independent of outcomes): flip each hit/miss with p=0.5."""
    rs = [r for r in rows if r["grade"] in ("hit", "miss") and r["direction"] != "neutral"]
    if not rs:
        return None
    k = sum(r["grade"] == "hit" for r in rs)
    rng = random.Random(seed)
    ge = sum(sum(rng.random() < 0.5 for _ in rs) >= k for _ in range(trials))
    return (ge + 1) / (trials + 1)


def baseline_hit_rates(world, rows: Sequence, cfg: dict) -> dict:
    """Same windows, same grader: always-long, prior-day sign, 5d momentum, coin flip, rates-only."""
    import datetime as dt

    from . import windows as W
    rng = random.Random(11)
    res = {k: [] for k in ("always_long", "prior_day", "momentum_5d", "coin_flip", "rates_only")}
    for r in rows:
        inst, d = r["instrument"], dt.date.fromisoformat(r["trade_date"])
        i = world.days.index(d)
        if i < 6:
            continue
        def dret(k, inst=inst):
            return sum(world.rets[(inst, world.days[k])].values())
        ws, we = dt.datetime.fromisoformat(r["window_start"]), dt.datetime.fromisoformat(r["window_end"])
        po, pc, _ = world.window_prices(inst, W.Window(r["horizon"], d, ws, we))
        ret = G.window_return(po, pc)
        calls = {"always_long": "bullish", "prior_day": "bullish" if dret(i - 1) > 0 else "bearish",
                 "momentum_5d": "bullish" if sum(dret(i - j) for j in range(1, 6)) > 0 else "bearish",
                 "coin_flip": rng.choice(("bullish", "bearish")),
                 "rates_only": "bearish" if world.state[d].z["real_yield"] > 0 else "bullish"}
        for k, c in calls.items():
            res[k].append(G.grade(c, ret, r["implied"], cfg["neutral_band_fraction"]))
    return {k: G.hit_rates(v) for k, v in res.items()}


def neutral_rate(rows: Sequence) -> float:
    return sum(r["direction"] == "neutral" for r in rows) / len(rows) if rows else 0.0
