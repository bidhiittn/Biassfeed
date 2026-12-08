"""T11 report-format helpers: already-priced status and the driver breakdown by bucket."""
from __future__ import annotations

STATUSES = ("unknown", "no_event", "not_applicable", "no_surprise", "priced", "partly", "not_priced",
            "faded", "overshoot")
BUCKETS = ("positioning", "rates", "oil", "inflation", "internals", "seasonal", "other")
DRIVER_BUCKET = {
    "washout": "positioning",
    "policy_hawkish_repricing": "rates", "real_yield": "rates", "breakeven": "rates", "term_premium": "rates",
    "policy_gap": "rates", "fed_communication": "rates",
    "oil_risk_premium": "oil",
    "inflation_surprise": "inflation", "inflation_pipeline": "inflation",
    "equity_internals": "internals", "revisions": "internals",
    "seasonal_analog": "seasonal",
}


def already_priced(applicable: bool = True, event_in_window: bool = True, surprise_z: float | None = None,
                   move_z: float | None = None, implied_sign: int = 1) -> str:
    """How much of an event surprise the market has already absorbed (priors, not calibrated).

    `implied_sign` = +1 if a positive surprise should push price up, -1 if down.
    reaction = move_z * implied_sign / |surprise_z|; >=1.5 overshoot, >=0.8 priced, >=0.3 partly,
    >=-0.3 not_priced, else faded. Surprise or move unknown -> "unknown" (never guessed).
    """
    if not applicable:
        return "not_applicable"
    if not event_in_window:
        return "no_event"
    if surprise_z is None or move_z is None:
        return "unknown"
    if abs(surprise_z) < 0.5:
        return "no_surprise"
    s = 1 if surprise_z > 0 else -1
    ratio = move_z * implied_sign * s / abs(surprise_z)
    return ("overshoot" if ratio >= 1.5 else "priced" if ratio >= 0.8 else "partly" if ratio >= 0.3
            else "not_priced" if ratio >= -0.3 else "faded")


def driver_breakdown(contributions: dict[str, float]) -> list[dict]:
    """Signed contribution and absolute share per bucket; shares sum to 1 (all 0 if nothing contributes)."""
    acc: dict[str, float] = {}
    for name, c in contributions.items():
        b = DRIVER_BUCKET.get(name, "other")
        acc[b] = acc.get(b, 0.0) + c
    tot = sum(abs(v) for v in acc.values())
    return [{"bucket": b, "contribution": round(acc[b], 6), "share": round(abs(acc[b]) / tot, 6) if tot else 0.0}
            for b in BUCKETS if b in acc]
