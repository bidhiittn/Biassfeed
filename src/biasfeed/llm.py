"""Provider-agnostic LLM client (Anthropic Messages API by default). The key comes from the environment only
(ANTHROPIC_API_KEY); it is never logged, stored or put in an exception message. Structured JSON out, validated."""
from __future__ import annotations

import json
import os
import re
import time
import urllib.error

from .connectors.base import Http, UrllibHttp

API_URL = "https://api.anthropic.com/v1/messages"
DEFAULT_MODEL = "claude-sonnet-5-5"  # configurable; verify the current model string for your account


class LLMError(Exception):
    pass


class LLMFormatError(LLMError):
    pass


def extract_json(text: str) -> dict:
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.I)
    try:
        v = json.loads(t)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", t, flags=re.S)
        if not m:
            raise LLMFormatError("no JSON object in response") from None
        try:
            v = json.loads(m.group(0))
        except json.JSONDecodeError as ex:
            raise LLMFormatError("invalid JSON") from ex
    if not isinstance(v, dict):
        raise LLMFormatError("JSON root is not an object")
    return v


class AnthropicClient:
    def __init__(self, api_key: str | None = None, model: str = DEFAULT_MODEL, http: Http | None = None,
                 max_tokens: int = 1500, retries: int = 2, sleep=time.sleep, url: str = API_URL):
        self._key = api_key or os.environ.get("ANTHROPIC_API_KEY")
        self.model, self.http, self.max_tokens, self.retries, self.sleep, self.url = model, http or UrllibHttp(), max_tokens, retries, sleep, url
        self.calls = 0

    @property
    def available(self) -> bool:
        return bool(self._key)

    def complete_text(self, system: str, user: str) -> str:
        if not self._key:
            raise LLMError("no API key configured")
        body = json.dumps({"model": self.model, "max_tokens": self.max_tokens, "system": system, "temperature": 0,
                           "messages": [{"role": "user", "content": user}]}).encode()
        headers = {"x-api-key": self._key, "anthropic-version": "2023-06-01", "content-type": "application/json"}
        for attempt in range(self.retries + 1):
            try:
                self.calls += 1
                raw = self.http.post(self.url, body, headers)
                parts = json.loads(raw)["content"]
                return "".join(p.get("text", "") for p in parts if p.get("type") == "text")
            except urllib.error.HTTPError as ex:
                if ex.code in (429, 500, 502, 503, 529) and attempt < self.retries:
                    self.sleep(min(2 ** attempt, 8))
                    continue
                raise LLMError(f"HTTP {ex.code}") from None
            except (KeyError, ValueError) as ex:
                raise LLMFormatError("unexpected response shape") from ex
            except OSError as ex:
                if attempt < self.retries:
                    self.sleep(min(2 ** attempt, 8))
                    continue
                raise LLMError(type(ex).__name__) from None
        raise LLMError("exhausted retries")

    def complete_json(self, system: str, payload: dict, required: tuple[str, ...] = ()) -> dict:
        text = self.complete_text(system, json.dumps(payload, default=str, separators=(",", ":")))
        out = extract_json(text)
        missing = [k for k in required if k not in out]
        if missing:
            raise LLMFormatError(f"missing keys: {missing}")
        return out


NARRATIVE_KEYS = ("main_idea", "key_reasons", "support", "counter", "why_this_window")
_DROP = {"prior", "analogs", "evidence_items"}


def narrative_complete(client: AnthropicClient):
    """Adapter for narrative.LLMNarrative: complete(system, packet) -> narrative.v1 dict (validator-gated downstream)."""
    def complete(system: str, packet: dict) -> dict:
        slim = {k: v for k, v in packet.items() if k not in _DROP}
        slim["driver_items"] = [{k: i[k] for k in ("evidence_id", "driver", "pillar", "z", "contribution", "numbers", "level_name", "unit", "source_ts")}
                                for i in packet["driver_items"]]
        return client.complete_json(system, slim, NARRATIVE_KEYS)
    return complete
