"""LLM analyses beyond the narrative (file 06/03): adversarial counter-case, post-mortem, Fed communication diff.
Direction and conviction stay deterministic; these return structured, validated outputs, cached by input hash,
with a call budget. Every method returns None when the LLM is unavailable or output fails validation."""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3

from .llm import AnthropicClient, LLMError

COUNTER_SYS = ("You are a risk reviewer for a macro bias service. Given the EVIDENCE PACKET, write the strongest case for the OPPOSITE of the "
               "stated bias using only packet evidence. Return JSON: {\"counter_summary\": str (<=60 words), \"counter_outweighs\": bool}. "
               "Set counter_outweighs true only if the opposing evidence is materially larger in weight than the supporting evidence. No new facts, no numbers not in the packet.")
POST_SYS = ("Write a 3 to 5 sentence post-mortem of a graded macro bias report. Use only the facts provided: bias, conviction, realized return, "
            "move versus implied move, top drivers. State what drove the window, whether the call worked, and which pillar was right or wrong. "
            "No trade advice. Return JSON: {\"post_mortem\": str, \"tags\": [one of data_surprise, regime_shift, positioning_squeeze, liquidity_air_pocket, false_alarm_real, none]}.")
FED_SYS = ("Compare two Federal Reserve communications. Score the CHANGE from previous to new on a hawk-dove scale in [-1, 1] "
           "(+1 more hawkish). Return JSON: {\"hawk_dove_delta\": float, \"key_changes\": [up to 5 short strings]}. Paraphrase only; never quote more than 8 words.")
TAGS = {"data_surprise", "regime_shift", "positioning_squeeze", "liquidity_air_pocket", "false_alarm_real", "none"}


class AnalysisService:
    def __init__(self, client: AnthropicClient | None, db: sqlite3.Connection, max_calls: int = 500):
        self.client, self.db, self.max_calls, self.used = client, db, max_calls, 0

    def _cached(self, task: str, payload: dict, system: str, required: tuple[str, ...]) -> dict | None:
        key = hashlib.sha256(json.dumps([task, getattr(self.client, "model", ""), system, payload], sort_keys=True, default=str).encode()).hexdigest()
        row = self.db.execute("SELECT response_json FROM analysis WHERE key=?", (key,)).fetchone()
        if row:
            return json.loads(row[0])
        if not self.client or not self.client.available or self.used >= self.max_calls:
            return None
        try:
            out = self.client.complete_json(system, payload, required)
        except LLMError:
            return None
        self.used += 1
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO analysis VALUES(?,?,?,?,?)",
                            (key, task, self.client.model, __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(), json.dumps(out)))
        return out

    def counter_case(self, packet: dict) -> dict | None:
        slim = {k: packet[k] for k in ("instrument", "horizon", "bias", "conviction_label", "composite", "regime")}
        slim["items"] = [{"id": i["evidence_id"], "driver": i["driver"], "contribution": round(i["contribution"], 4), "numbers": i["numbers"]}
                         for i in packet["driver_items"] if abs(i["contribution"]) > 1e-9]
        out = self._cached("counter", slim, COUNTER_SYS, ("counter_summary", "counter_outweighs"))
        if out is None or not isinstance(out["counter_outweighs"], bool) or not isinstance(out["counter_summary"], str):
            return None
        return {"counter_summary": out["counter_summary"][:600], "counter_outweighs": out["counter_outweighs"]}

    def post_mortem(self, facts: dict) -> dict | None:
        out = self._cached("post_mortem", facts, POST_SYS, ("post_mortem", "tags"))
        if out is None:
            return None
        text = out["post_mortem"]
        n_sent = len([s for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s])
        allowed = {round(float(v), 2) for v in facts.get("numbers", [])}
        nums = [float(x) for x in re.findall(r"(?<![\w.])\d+(?:\.\d+)?", text)]
        if not 3 <= n_sent <= 5 or any(round(n, 2) not in allowed for n in nums):
            return None
        tags = [t for t in out["tags"] if t in TAGS] or ["none"]
        return {"post_mortem": text, "tags": tags}

    def fed_diff(self, previous: str, new: str) -> dict | None:
        out = self._cached("fed_diff", {"previous": previous[:6000], "new": new[:6000]}, FED_SYS, ("hawk_dove_delta", "key_changes"))
        if out is None:
            return None
        try:
            v = max(-1.0, min(1.0, float(out["hawk_dove_delta"])))
        except (TypeError, ValueError):
            return None
        return {"hawk_dove_delta": v, "key_changes": [str(x)[:120] for x in out["key_changes"]][:5]}
