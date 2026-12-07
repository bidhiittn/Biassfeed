"""T3 cross-asset confirmation: do the other markets move the way this call implies?

Pure functions. `moves_pct` maps instrument -> percent move since the prior close; a missing
instrument is excluded (never zero-filled), a move smaller than `min_move` counts as neither
agreeing nor disagreeing but still dilutes the score.
"""
from __future__ import annotations

PANEL = ("ES", "NQ", "RTY", "CL", "UST2Y", "UST10Y", "UST30Y", "S2S10", "GC", "DXY", "EURUSD")

# Expected sign of each other asset's move under a BULLISH call on the key.
EXPECTED: dict[str, dict[str, int]] = {
    "ES": {"NQ": 1, "RTY": 1, "DXY": -1, "EURUSD": 1},
    "NQ": {"ES": 1, "RTY": 1, "DXY": -1, "EURUSD": 1},
    "RTY": {"ES": 1, "NQ": 1, "UST2Y": -1, "DXY": -1},
    "GC": {"DXY": -1, "EURUSD": 1, "UST10Y": -1},
}


def rebase(series: list[float], prior_close: float) -> list[float]:
    """Rebase a price series so the prior close = 100."""
    if prior_close == 0:
        raise ValueError("prior_close must be non-zero")
    return [100.0 * v / prior_close for v in series]


def confirmation(inst: str, bias: str, moves_pct: dict[str, float], min_move: float = 0.05) -> float | None:
    """score = (agree - disagree) / n in [-1, 1]; None for a neutral call or no usable data."""
    if bias == "neutral" or inst not in EXPECTED:
        return None
    flip = 1 if bias == "bullish" else -1
    agree = disagree = n = 0
    for other, sign in EXPECTED[inst].items():
        m = moves_pct.get(other)
        if m is None:
            continue
        n += 1
        if abs(m) < min_move:
            continue
        if m * sign * flip > 0:
            agree += 1
        else:
            disagree += 1
    return None if n == 0 else (agree - disagree) / n


def conviction_multiplier(score: float | None) -> float:
    """0.8 at full disagreement, 1.0 at full agreement; 1.0 when there is no evidence."""
    return 1.0 if score is None else 0.8 + 0.2 * (score + 1.0) / 2.0
