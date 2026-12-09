import datetime as dt
import json

import pytest

from biasfeed.llm_gemini import make_complete, narrator_from_env, parse_json_text
from biasfeed.pipeline import Pipeline
from biasfeed.synth import SynthWorld

KEY = "AQ.testsecretkey123"


class FakeHttp:
    def __init__(self, text=None, err=None):
        self.text, self.err, self.calls = text, err, []

    def post(self, url, body, headers=None):
        self.calls.append((url, body, headers))
        if self.err:
            raise self.err
        return json.dumps({"candidates": [{"content": {"parts": [{"text": self.text}]}}]}).encode()


def test_key_only_in_header_and_json_parsed():
    h = FakeHttp('```json\n{"main_idea": "x"}\n```')
    out = make_complete(KEY, http=h)("SYS", {"a": 1})
    assert out == {"main_idea": "x"}
    url, body, hdr = h.calls[0]
    assert KEY not in url and KEY.encode() not in body and hdr["x-goog-api-key"] == KEY
    assert json.loads(body)["systemInstruction"]["parts"][0]["text"] == "SYS"


def test_bad_responses_raise():
    with pytest.raises(ValueError):
        parse_json_text("[1,2]")
    with pytest.raises(ValueError):
        make_complete(KEY, http=FakeHttp("not json at all"))("s", {})
    class Blocked(FakeHttp):
        def post(self, *a, **k):
            return b'{"candidates": []}'
    with pytest.raises(ValueError, match="blocked"):
        make_complete(KEY, http=Blocked())("s", {})


def test_env_gating():
    assert narrator_from_env({}) is None
    assert narrator_from_env({"GEMINI_API_KEY": KEY, "BIASFEED_LLM": "0"}) is None
    assert narrator_from_env({"GEMINI_API_KEY": KEY}).version == "gemini-gemini-flash-latest"


def test_pipeline_falls_back_to_template_when_llm_fails_or_invents_numbers():
    w = SynthWorld(start=dt.date(2026, 1, 5), end=dt.date(2026, 3, 20), seed=21)
    days = [d for d in w.days if d <= dt.date(2026, 3, 13)]
    bad = {"main_idea": "Rates fell 97.31 percent, which nobody supplied.", "key_reasons": [], "support": [], "counter": [], "why_this_window": "x"}
    for h in (FakeHttp(err=OSError("down")), FakeHttp(json.dumps(bad))):
        p = Pipeline(w, narrator=narrator_from_env({"GEMINI_API_KEY": KEY}, h))
        p.run_period(days[-3], days[-3])
        assert p.stats["held"] == 0 and p.stats["published"] > 0 and p.stats["degraded_narratives"] == p.stats["published"]
        assert h.calls  # the LLM was actually tried first
