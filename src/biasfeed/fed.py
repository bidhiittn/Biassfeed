"""Federal Reserve analysis (file 03 A): policy-rule gap, market-implied path, communication hawk/dove scoring and diffs, SEP dots."""
from __future__ import annotations

import difflib
import math
import re
import statistics


# ---- reaction functions (nominal policy rate, percent) ----
def taylor_1993(infl: float, gap: float, r_star: float = 2.0, target: float = 2.0) -> float:
    return infl + r_star + 0.5 * (infl - target) + 0.5 * gap


def balanced_approach(infl: float, gap: float, r_star: float = 2.0, target: float = 2.0) -> float:
    return infl + r_star + 0.5 * (infl - target) + 1.0 * gap


def inertial(prev_rate: float, infl: float, gap: float, rho: float = 0.85, r_star: float = 2.0, target: float = 2.0) -> float:
    return rho * prev_rate + (1 - rho) * balanced_approach(infl, gap, r_star, target)


def rule_rates(infl: float, gap: float, prev_rate: float, r_star: float = 2.0, target: float = 2.0) -> dict:
    r = {"taylor_1993": taylor_1993(infl, gap, r_star, target), "balanced": balanced_approach(infl, gap, r_star, target),
         "inertial": inertial(prev_rate, infl, gap, 0.85, r_star, target)}
    r["mean"] = sum(r.values()) / 3
    return r


def policy_gap_bp(implied_rate: float, rules: dict) -> dict:
    """rule - implied, in bp. POSITIVE = market priced too dovish vs the rules = hawkish-repricing risk."""
    return {k: round((v - implied_rate) * 100, 1) for k, v in rules.items()}


# ---- market-implied path from fed funds futures ----
def meeting_implied_rate(price: float, r0: float, meeting_day: int, days_in_month: int) -> float | None:
    """Post-meeting rate implied by the month's contract (avg rate = 100 - price). None if too few days remain to be reliable."""
    remaining = days_in_month - meeting_day
    if remaining < 7:
        return None
    avg = 100.0 - price
    return (avg * days_in_month - r0 * meeting_day) / remaining


def prob_move(r1: float, r0: float, step: float = 0.25) -> float:
    """Signed probability of a one-step move (negative = cut), clipped to [-1, 1]."""
    return max(-1.0, min(1.0, (r1 - r0) / step))


# ---- communication ----
HAWK = [(r"inflation (?:remains|remain|is) (?:elevated|high|somewhat elevated)", 1.0), (r"further (?:tightening|firming|increases?)", 1.5),
        (r"additional (?:policy )?firming", 1.5), (r"sufficiently restrictive", 0.8), (r"upside risks? to inflation", 1.0),
        (r"strong(?:er)? labor market", 0.6), (r"not yet (?:confident|appropriate)", 0.8), (r"remain(?:s)? highly attentive to inflation risks", 1.0),
        (r"raise the target range", 1.5), (r"reduc(?:e|ing) (?:its )?holdings", 0.5), (r"tight(?:er)? (?:financial|credit) conditions? .*? (?:not|no) ", 0.2)]
DOVE = [(r"downside risks? to (?:employment|growth|the labor market)", 1.0), (r"lower(?:ing)? the target range", 1.5), (r"reduce restraint", 1.2),
        (r"progress on inflation", 0.8), (r"inflation has (?:eased|moderated|declined)", 1.0), (r"cooling (?:in the )?labor market", 0.8),
        (r"labor market (?:has )?(?:cooled|softened)", 0.8), (r"balance of risks (?:has )?(?:shifted|moved)", 0.6), (r"easing", 0.8),
        (r"pause", 0.4), (r"slow(?:ing)? the pace of (?:runoff|balance sheet)", 0.8), (r"cut(?:ting)? (?:rates|the policy rate)", 1.2)]
SPEAKER_W = {"chair": 1.0, "vice_chair": 0.8, "voter": 0.5, "non_voter": 0.25}


def _count(text: str, table) -> float:
    t = text.lower()
    return sum(w * len(re.findall(p, t)) for p, w in table)


def score_text(text: str) -> float:
    """Hawk-dove level in [-1, 1] (+ = hawkish) from a phrase lexicon. A lexicon baseline; validate against human labels."""
    h, d = _count(text, HAWK), _count(text, DOVE)
    return math.tanh((h - d) / 2.0)


def _sents(text: str) -> list[str]:
    return [re.sub(r"\s+", " ", s).strip() for s in re.split(r"(?<=[.!?])\s+", text) if len(s.strip()) > 15]


def diff_statements(prev: str, new: str) -> dict:
    """The surprise is the diff, not the level: score added sentences minus removed sentences."""
    a, b = _sents(prev), _sents(new)
    sm = difflib.SequenceMatcher(a=[x.lower() for x in a], b=[x.lower() for x in b], autojunk=False)
    added, removed = [], []
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op in ("replace", "insert"):
            added += b[j1:j2]
        if op in ("replace", "delete"):
            removed += a[i1:i2]
    delta = math.tanh((_count(" ".join(added), HAWK) - _count(" ".join(added), DOVE) - (_count(" ".join(removed), HAWK) - _count(" ".join(removed), DOVE))) / 2.0)
    return {"delta": delta, "level_prev": score_text(prev), "level_new": score_text(new), "added": added, "removed": removed}


def communication_surprise(items: list[tuple[float, str, bool]]) -> float:
    """items: (delta in [-1,1], role, blackout_adjacent). Role-weighted mean, blackout-adjacent items halved; clipped to [-1, 1]."""
    num = den = 0.0
    for delta, role, blackout in items:
        w = SPEAKER_W[role] * (0.5 if blackout else 1.0)
        num += w * delta
        den += w
    return max(-1.0, min(1.0, num / den)) if den else 0.0


def dots_summary(dots: list[float], prior_median: float | None = None) -> dict:
    s = sorted(dots)
    q = statistics.quantiles(s, n=4) if len(s) >= 4 else [s[0], statistics.median(s), s[-1]]
    med = statistics.median(s)
    return {"median": med, "iqr": q[2] - q[0], "shift_bp": None if prior_median is None else round((med - prior_median) * 100, 1),
            "dispersed": (q[2] - q[0]) >= 0.75}
