"""Pre-registered outcome grading and track-record metrics (file 08). Do not change retroactively."""
from __future__ import annotations

import math
from collections.abc import Sequence

HIT, MISS, FLAT = "hit", "miss", "flat"


def window_return(p_open: float, p_close: float) -> float:
    if p_open <= 0 or p_close <= 0:
        raise ValueError("prices must be positive")
    return math.log(p_close / p_open)


def implied_move(vol_index_level: float, variance_share: float = 1.0) -> float:
    """1-sigma window move from a vol index (VIX/VXN/RVX/GVZ): idx/100/sqrt(252) scaled by variance clock."""
    if vol_index_level <= 0 or variance_share <= 0:
        raise ValueError("bad inputs")
    return vol_index_level / 100.0 / math.sqrt(252.0) * math.sqrt(variance_share)


def grade(call: str, ret: float, implied: float, eps_fraction: float = 0.25) -> str:
    eps = eps_fraction * implied
    if call == "bullish":
        return HIT if ret > eps else MISS if ret < -eps else FLAT
    if call == "bearish":
        return HIT if ret < -eps else MISS if ret > eps else FLAT
    if call == "neutral":
        return HIT if abs(ret) <= eps else MISS if abs(ret) > implied else FLAT
    raise ValueError(f"unknown call {call!r}")


def signed_standardized(call: str, ret: float, implied: float) -> float | None:
    s = {"bullish": 1.0, "bearish": -1.0}.get(call)
    return None if s is None else s * ret / implied


def excursions(call: str, p_open: float, path: Sequence[float]) -> tuple[float, float] | None:
    """MFE, MAE in log-return terms in the call's direction; None for neutral."""
    s = {"bullish": 1.0, "bearish": -1.0}.get(call)
    if s is None or not path:
        return None
    rets = [s * math.log(p / p_open) for p in path]
    return max(0.0, max(rets)), min(0.0, min(rets))


def wilson(k: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return ((c - h) / d, (c + h) / d)


def hit_rates(grades: Sequence[str]) -> dict:
    hits, misses, flats = grades.count(HIT), grades.count(MISS), grades.count(FLAT)
    n = len(grades)
    sign_n = hits + misses
    return {
        "n": n,
        "hits": hits,
        "misses": misses,
        "flats": flats,
        "sign_accuracy": hits / sign_n if sign_n else None,
        "sign_ci": wilson(hits, sign_n) if sign_n else None,
        "strict": hits / n if n else None,
        "strict_ci": wilson(hits, n) if n else None,
    }


def brier(probs: Sequence[float], outcomes: Sequence[int]) -> float:
    if len(probs) != len(outcomes) or not probs:
        raise ValueError("need equal, non-empty inputs")
    return sum((p - o) ** 2 for p, o in zip(probs, outcomes)) / len(probs)


def log_loss(probs: Sequence[float], outcomes: Sequence[int], eps: float = 1e-12) -> float:
    return -sum(
        o * math.log(max(p, eps)) + (1 - o) * math.log(max(1 - p, eps)) for p, o in zip(probs, outcomes)
    ) / len(probs)


def reliability(probs: Sequence[float], outcomes: Sequence[int], bins: int = 10) -> list[dict]:
    out = []
    for b in range(bins):
        lo, hi = b / bins, (b + 1) / bins
        idx = [i for i, p in enumerate(probs) if lo <= p < hi or (b == bins - 1 and p == 1.0)]
        if idx:
            out.append(
                {
                    "bin": (lo, hi),
                    "n": len(idx),
                    "mean_pred": sum(probs[i] for i in idx) / len(idx),
                    "realized": sum(outcomes[i] for i in idx) / len(idx),
                }
            )
    return out


def ece(probs: Sequence[float], outcomes: Sequence[int], bins: int = 10) -> float:
    n = len(probs)
    return sum(r["n"] / n * abs(r["mean_pred"] - r["realized"]) for r in reliability(probs, outcomes, bins))


def relative_skill(brier_model: float, brier_baseline: float) -> float:
    return 1.0 - brier_model / brier_baseline
