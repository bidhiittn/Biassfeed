"""Champion/challenger promotion (file 08 s5) and drift monitoring."""
from __future__ import annotations

import random
from collections import defaultdict

from . import grading as G


def _paired(champ: dict, chal: dict):
    keys = sorted(set(champ) & set(chal))
    return keys, [champ[k] for k in keys], [chal[k] for k in keys]


def promotion_check(champ_rows, chal_rows, *, shadow_days: int, min_windows: int = 200, min_days: int = 60,
                    B: int = 400, seed: int = 9) -> dict:
    """Rows are ledger rows with p_correct (directional, graded). All four criteria must pass."""
    def prep(rows):
        return {(r["instrument"], r["horizon"], r["window_start"]): r for r in rows
                if r["p_correct"] is not None and r["grade"] in ("hit", "miss") and r["direction"] != "neutral"}
    c, h = prep(champ_rows), prep(chal_rows)
    keys = sorted(set(c) & set(h))
    out = {"n_common": len(keys), "shadow_days": shadow_days, "passed": False, "reasons": []}
    if shadow_days < min_days:
        out["reasons"].append(f"shadow period {shadow_days}d < {min_days}d")
    if len(keys) < min_windows:
        out["reasons"].append(f"common graded windows {len(keys)} < {min_windows}")
    if len(keys) < 10:
        return out
    yc = [int(c[k]["grade"] == "hit") for k in keys]
    yh = [int(h[k]["grade"] == "hit") for k in keys]
    pc, ph = [c[k]["p_correct"] for k in keys], [h[k]["p_correct"] for k in keys]
    diffs = [((a - y) ** 2) - ((b - z) ** 2) for a, y, b, z in zip(pc, yc, ph, yh)]  # >0 => challenger better
    wk = defaultdict(list)
    for k, d in zip(keys, diffs):
        wk[c[k]["week"]].append(d)
    rng, ws = random.Random(seed), list(wk)
    boots = []
    for _ in range(B):
        s = [x for w in (rng.choice(ws) for _ in ws) for x in wk[w]]
        boots.append(sum(s) / len(s))
    mean = sum(diffs) / len(diffs)
    mb = sum(boots) / B
    se = (sum((x - mb) ** 2 for x in boots) / (B - 1)) ** 0.5
    ece_c, ece_h = G.ece(pc, yc), G.ece(ph, yh)
    regimes = defaultdict(lambda: ([], []))
    for k, d in zip(keys, diffs):
        regimes[c[k]["regime"]][0].append(d)
    worse = [r for r, (v, _) in regimes.items() if len(v) >= 30 and sum(v) / len(v) < -se]
    out.update({"brier_gain": mean, "se": se, "ece_champion": ece_c, "ece_challenger": ece_h, "regimes_worse": worse})
    if mean <= se:
        out["reasons"].append("Brier improvement not larger than 1 standard error (snooping alarm)")
    if ece_h > ece_c:
        out["reasons"].append("challenger ECE worse than champion")
    if worse:
        out["reasons"].append(f"worse in regime bucket(s): {worse}")
    out["passed"] = not out["reasons"]
    return out


def cusum_alarm(errors: list[float], k: float = 0.1, h: float = 5.0) -> bool:
    """One-sided CUSUM on (observed - expected) accuracy deficits; True when drift is flagged."""
    s = 0.0
    for e in errors:
        s = max(0.0, s + e - k)
        if s > h:
            return True
    return False


def psi(expected: list[float], actual: list[float], bins: int = 10) -> float:
    """Population stability index of a feature between a reference and a recent sample."""
    import math
    lo, hi = min(expected), max(expected)
    if hi == lo:
        return 0.0
    def hist(xs):
        c = [0] * bins
        for x in xs:
            c[min(bins - 1, max(0, int((x - lo) / (hi - lo) * bins)))] += 1
        return [(v + 0.5) / (len(xs) + 0.5 * bins) for v in c]
    e, a = hist(expected), hist(actual)
    return sum((ai - ei) * math.log(ai / ei) for ei, ai in zip(e, a))
