"""Gemini adapter for LLMNarrative. The LLM writes validated text only; direction, conviction and numbers stay deterministic.

Key: GEMINI_API_KEY from the environment only (Codespaces secret), sent in the x-goog-api-key header, never in a URL or log.
Any provider error, bad JSON or validator failure makes the pipeline retry, then fall back to the deterministic template.
"""
from __future__ import annotations

import json
import os
import re
import urllib.request
from collections.abc import Callable

from .connectors.base import Http
from .narrative import LLMNarrative

ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
DEFAULT_MODEL = "gemini-flash-latest"


def parse_json_text(text: str) -> dict:
    t = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", text.strip())
    out = json.loads(t)
    if not isinstance(out, dict):
        raise ValueError("model did not return a JSON object")
    return out


def make_complete(api_key: str, model: str = DEFAULT_MODEL, http: Http | None = None, timeout: float = 25.0) -> Callable[[str, dict], dict]:
    def complete(system: str, packet: dict) -> dict:
        body = json.dumps({"systemInstruction": {"parts": [{"text": system}]},
                           "contents": [{"role": "user", "parts": [{"text": json.dumps(packet, default=str)}]}],
                           "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json"}}).encode()
        url, hdr = ENDPOINT.format(model=model), {"Content-Type": "application/json", "x-goog-api-key": api_key}
        if http is not None:
            raw = http.post(url, body, hdr)
        else:
            req = urllib.request.Request(url, data=body, headers=hdr, method="POST")
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read()
        doc = json.loads(raw)
        try:
            return parse_json_text(doc["candidates"][0]["content"]["parts"][0]["text"])
        except (KeyError, IndexError) as ex:
            raise ValueError("empty or blocked Gemini response") from ex
    return complete


def narrator_from_env(env=None, http: Http | None = None) -> LLMNarrative | None:
    env = os.environ if env is None else env
    key = (env.get("GEMINI_API_KEY") or "").strip()
    if not key or env.get("BIASFEED_LLM") == "0":
        return None
    n = LLMNarrative(make_complete(key, env.get("GEMINI_MODEL") or DEFAULT_MODEL, http))
    n.version = "gemini-" + (env.get("GEMINI_MODEL") or DEFAULT_MODEL)
    return n
