"""False-alarm filter (file 03 E): shock vs crisis vs false alarm. Only systemic / large strain may move conviction."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Narrative:
    name: str
    channel_quantified: bool  # 1. transmission channel to earnings/rates/conditions within horizon, quantified
    large_vs_buffers: bool  # 2. magnitude large relative to economy and buffers
    priced: bool  # 3. already priced (curve, spreads, vol, positioning)
    backstop_credible: bool  # 4. credible, timely policy backstop
    novel: bool  # 5. new information vs recycled headline


def triage(n: Narrative) -> str:
    """Returns 'systemic' | 'strain' | 'false_alarm'."""
    score = (
        int(n.channel_quantified) + int(n.large_vs_buffers) + int(not n.priced)
        + int(not n.backstop_credible) + int(n.novel)
    )
    if not n.channel_quantified:
        return "false_alarm"  # no quantified transmission channel inside the horizon
    if not n.novel:
        return "strain" if score >= 4 else "false_alarm"
    return "systemic" if score >= 5 else "strain" if score == 4 else "false_alarm"


def may_move_conviction(tag: str, n: Narrative) -> bool:
    return tag == "systemic" or (tag == "strain" and n.large_vs_buffers)
