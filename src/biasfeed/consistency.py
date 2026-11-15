"""Cross-asset consistency (file 05): published set must be coherent; flags go to the admin console."""
from __future__ import annotations

import math

SHARED_GOLD_EQUITY = ("real_yield", "usd")


def _top(res: dict, n: int = 3) -> list[str]:
    return [k for k, _ in sorted(res["contributions"].items(), key=lambda kv: -abs(kv[1]))[:n]]


def consistency_report(results: dict[str, dict]) -> list[dict]:
    """results: instrument -> {direction, contributions, conviction_label}. Returns flags (rule, instruments, action)."""
    flags = []
    d = {k: v["direction"] for k, v in results.items()}
    if d.get("NQ") == d.get("ES") == "bearish" and d.get("RTY") == "bullish":
        if set(_top(results["RTY"])) <= set(_top(results["NQ"])):
            flags.append({"rule": "divergent_equity_calls_without_distinct_pillars", "instruments": ["NQ", "ES", "RTY"],
                          "action": "downgrade_one_bucket_on_one_asset"})
    if d.get("GC") == "bullish" and d.get("NQ") == "bullish":
        shared = [s for s in SHARED_GOLD_EQUITY if s in _top(results["GC"]) and s in _top(results["NQ"])]
        if not shared:
            flags.append({"rule": "gold_and_nq_bullish_without_shared_driver", "instruments": ["GC", "NQ"], "action": "manual_review"})
    return flags


def bias_vs_return_correlation(biases: list[int], returns: list[float]) -> float | None:
    n = len(biases)
    if n < 3:
        return None
    mb, mr = sum(biases) / n, sum(returns) / n
    sb = math.sqrt(sum((b - mb) ** 2 for b in biases))
    sr = math.sqrt(sum((r - mr) ** 2 for r in returns))
    return None if sb == 0 or sr == 0 else sum((b - mb) * (r - mr) for b, r in zip(biases, returns)) / (sb * sr)
