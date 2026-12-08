"""Narrative layer (file 06). Deterministic template writer + provider-agnostic LLM adapter with validator-gated fallback.
The writer receives an evidence packet and may never change bias, conviction or numbers."""
from __future__ import annotations

from collections.abc import Callable

SYSTEM_PROMPT = """You are the macro writer for a futures bias service covering ES, NQ, RTY and GC.
You receive an EVIDENCE PACKET (JSON). You write the report text only.

HARD RULES
1. Never change the bias, conviction, probability or any number given in the packet.
2. Every factual statement must be supported by an evidence_id from the packet. Do not use outside knowledge for facts, prices, dates, or data. If the packet lacks something, omit it.
3. Use plain, precise macro language. State the dominant driver, the main counter-driver, and why the net call, in that order.
4. Say "low conviction" language when the label is low: hedge appropriately, name what would change the view.
5. Discount false alarms explicitly in a short "considered and discounted" line when the packet flags them.
6. No trade instructions, no entries/stops/targets, no sizing, no promises. No hype words.
7. Write times in New York time. Dates as "Wed, Sep 23, 2026".
8. Respect length limits: main_idea 45 to 90 words; each key_reason <= 28 words; why_this_window <= 60 words.
9. Paraphrase doctrine chunks; never quote copyrighted text.
Return JSON matching schema narrative.v1 only."""

NAMES = {"ES": "the S&P 500", "NQ": "the Nasdaq 100", "RTY": "the Russell 2000", "GC": "gold"}
PH = {
    "real_yield": ("rising ten year real yields", "falling ten year real yields"),
    "usd": ("a firmer dollar", "a softer dollar"),
    "credit_stress": ("wider credit spreads", "tighter credit spreads"),
    "policy_hawkish_repricing": ("a hawkish repricing of the Fed path", "a dovish repricing of the Fed path"),
    "breakeven": ("higher inflation breakevens", "lower inflation breakevens"),
    "term_premium": ("a higher term premium", "a lower term premium"),
    "liquidity": ("expanding dollar liquidity", "draining dollar liquidity"),
    "revisions": ("rising earnings revisions", "falling earnings revisions"),
    "inflation_surprise": ("a hot inflation surprise", "a soft inflation surprise"),
    "growth_surprise": ("a strong growth surprise", "a weak growth surprise"),
    "geopolitics_systemic": ("a systemic geopolitical shock", "easing geopolitical stress"),
    "policy_gap": ("a market priced too dovishly against policy rules", "a market priced too hawkishly against policy rules"),
    "fed_communication": ("a more hawkish Fed message", "a more dovish Fed message"),
    "consumer_strength": ("firmer consumer data", "softer consumer data"),
    "research_signal": ("a constructive research consensus", "a cautious research consensus"),
    "washout": ("a forced-selling washout that has run its course", "crowded and complacent positioning"),
    "oil_risk_premium": ("a rising oil risk premium", "a fading oil risk premium"),
    "equity_internals": ("firmer equity internals", "weaker equity internals"),
    "seasonal_analog": ("a favorable seasonal analog", "an unfavorable seasonal analog"),
    "inflation_pipeline": ("a re-accelerating inflation pipeline", "a cooling inflation pipeline"),
}
PILLAR_TAG = {"P1": "policy", "P2": "rates", "P3": "inflation", "P4": "growth", "P5": "liquidity", "P6": "credit",
              "P7": "dollar", "P8": "earnings", "P9": "positioning", "P10": "geopolitics", "P11": "research"}
WHY = {
    "overnight": "This window spans the Asia and London sessions into the 08:30 data, when rates and dollar moves carry most of the information.",
    "rth": "The cash session follows the 08:30 prints, so surprises against consensus and the first rates reaction carry most of the information.",
    "daily": "The daily window combines the overnight and cash sessions into a single macro call, so both blocks of information count.",
    "weekly": "The weekly window weights structural pillars such as policy path, credit and liquidity, and the density of scheduled events across five sessions.",
}
REASON = {
    "major_data_at_0830": "major data lands at the edge of the window",
    "degraded_data": "a critical data series is stale",
    "calibrating_high_locked": "the model is still calibrating",
    "new_model_first_reports": "the model is still new",
    "conflicting_event_ahead": "a policy event sits ahead inside the window",
    "neutral_max_medium": "the composite sits inside the neutral zone",
    "kill_switch": "the operator has locked high conviction",
    "fragility_dampener": "financial fragility is elevated and bubbles are poor timing tools",
    "adversarial_counter": "the strongest opposing case carries comparable weight",
}


def _cap(s: str) -> str:
    return s[0].upper() + s[1:]


def _clause(item: dict) -> str:
    ph = PH[item["driver"]][0 if item["z"] >= 0 else 1]
    num = item["numbers"][0]
    if item["unit"] == "sigma":
        return f"{ph} ({num} sigma)"
    last = item["level_name"].split()[-1].lower()
    name = "" if last in ph.lower() else item["level_name"] + " "  # avoid repeating "term premium (term premium 0.55 percent)"
    return f"{ph} ({name}{num} {item['unit']})"


class TemplateNarrative:
    version = "template-1.0"

    def generate(self, packet: dict) -> dict:
        inst, bias, label = packet["instrument"], packet["bias"], packet["conviction_label"]
        items = sorted(packet["driver_items"], key=lambda x: -abs(x["contribution"]))
        items = [i for i in items if abs(i["contribution"]) > 1e-9]
        sign = 1 if packet["composite"] >= 0 else -1
        name = NAMES[inst]
        parts = [f"{_cap(bias)}, with {label} conviction."]
        if items:
            dom = items[0]
            eff = "supports" if dom["contribution"] > 0 else "weighs on"
            parts.append(f"{_cap(_clause(dom))} {eff} {name} and is the dominant driver of the net call.")
            opp = next((i for i in items[1:] if i["contribution"] * dom["contribution"] < 0), None)
            if opp:
                eff2 = "supports" if opp["contribution"] > 0 else "weighs on"
                parts.append(f"{_cap(_clause(opp))} {eff2} {name} the other way but carries less weight at this horizon.")
            else:
                parts.append("No material counter-driver registers in the evidence at this horizon.")
        else:
            parts.append("No driver carries material weight, so the evidence does not support a directional call.")
        why = [REASON[c] for c in packet["caps"] if c in REASON]
        if packet["event_density_high"] and not why:
            why = ["event risk is elevated inside the window"]
        if not why:
            why = ["pillar agreement is moderate" if bias != "neutral" else "offsetting drivers net to a small composite"]
        parts.append(f"The call is held at {label} conviction because {why[0]}.")
        parts.append(f"The regime reads as {packet['regime'].replace('_', ' ')}, which sets the sign of growth surprises for the equity indices.")
        if packet["discounted"]:
            parts.append("Considered and discounted: a geopolitical headline classed as a false alarm.")
        while len(" ".join(parts).split()) > 90 and len(parts) > 3:
            parts.pop(-2 if packet["discounted"] else -1)
        main = " ".join(parts)
        reasons = []
        for it in items[:4]:
            eff = "supports" if it["contribution"] > 0 else "weighs on"
            reasons.append({"pillar": PILLAR_TAG[it["pillar"]], "text": f"{_cap(_clause(it))} {eff} {name}.",
                            "evidence_ids": [it["evidence_id"]]})
        if not reasons:
            reasons = [{"pillar": "rates", "text": "No pillar carries material weight.", "evidence_ids": [packet["driver_items"][0]["evidence_id"]]}]
        counter = [i["evidence_id"] for i in items if i["contribution"] * sign < 0][:3]
        support = [i["evidence_id"] for i in items if i["contribution"] * sign > 0][:3]
        return {"main_idea": main, "key_reasons": reasons, "support": support, "counter": counter,
                "why_this_window": WHY[packet["horizon"]]}


class LLMNarrative:
    """Provider-agnostic adapter. `complete(system, packet) -> dict` must return JSON matching narrative.v1."""

    version = "llm-adapter-1.0"

    def __init__(self, complete: Callable[[str, dict], dict]):
        self.complete = complete

    def generate(self, packet: dict) -> dict:
        return self.complete(SYSTEM_PROMPT, packet)
