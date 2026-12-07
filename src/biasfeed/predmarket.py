"""T4 prediction-market odds as an event-risk input. Parsers are pure; endpoints are UNVERIFIED.

Kalshi: https://api.elections.kalshi.com/trade-api/v2/markets  (UNVERIFIED, verify live before use)
Polymarket: https://gamma-api.polymarket.com/markets            (UNVERIFIED, verify live before use)
"""
from __future__ import annotations

import datetime as dt
import json

KALSHI_URL_UNVERIFIED = "https://api.elections.kalshi.com/trade-api/v2/markets"
POLYMARKET_URL_UNVERIFIED = "https://gamma-api.polymarket.com/markets"


def parse_kalshi(market: dict) -> float | None:
    """Probability in [0,1]: last_price/100, else the mid of yes bid/ask; None when neither exists."""
    last = market.get("last_price")
    if last:
        return float(last) / 100.0
    bid, ask = market.get("yes_bid"), market.get("yes_ask")
    if bid is not None and ask is not None and (bid or ask):
        return (float(bid) + float(ask)) / 200.0
    return None


def parse_polymarket(market: dict) -> float | None:
    """First outcome price. `outcomePrices` arrives as a JSON-encoded string or a list."""
    raw = market.get("outcomePrices")
    if raw is None:
        return None
    try:
        vals = json.loads(raw) if isinstance(raw, str) else raw
        p = float(vals[0])
    except (ValueError, TypeError, IndexError):
        return None
    return p if 0.0 <= p <= 1.0 else None


def event_weight(now: dt.datetime, event_ts: dt.datetime, lead_days: float = 14.0) -> float:
    """Ramps linearly 0 -> 1 over the lead window, then is exactly 0 at and after the event."""
    if now >= event_ts:
        return 0.0
    left_days = (event_ts - now).total_seconds() / 86400.0
    return max(0.0, min(1.0, 1.0 - left_days / lead_days))


def odds_reaction(prob_now: float, prob_prev: float) -> float:
    """Change in implied probability, in percentage points."""
    return 100.0 * (prob_now - prob_prev)


def odds_driver_z(delta_pp: float, weight: float, z_per_10pp: float = 1.0) -> float:
    """Driver z from an odds move; prior scaling (10pp at full weight = 1 z), clipped to +-3."""
    return max(-3.0, min(3.0, z_per_10pp * weight * delta_pp / 10.0))
