"""Financial-history layer (Kindleberger/Minsky stages, LTCM, 2008, low-rate distortions). It informs FRAGILITY and CONTEXT only:
bubbles are poor timing tools (file 03 E), so fragility dampens bullish conviction and never sets direction."""
from __future__ import annotations

import math
from pathlib import Path

import yaml

EP_PATH = Path(__file__).resolve().parents[2] / "config" / "episodes.yaml"
FEATURES = ("credit_growth", "leverage", "valuation", "complacency", "speculative_finance", "rates_too_low", "liquidity_mismatch")
WEIGHTS = {"credit_growth": 0.18, "leverage": 0.20, "valuation": 0.15, "complacency": 0.12, "speculative_finance": 0.12, "rates_too_low": 0.08, "liquidity_mismatch": 0.15}
assert abs(sum(WEIGHTS.values()) - 1.0) < 1e-9 and set(WEIGHTS) == set(FEATURES)
BOOKS = {"KIN": "Kindleberger, Manias, Panics, and Crashes", "SOR": "Sorkin, Too Big to Fail", "CHA": "Chancellor, The Price of Time",
         "LOW": "Lowenstein, When Genius Failed"}


def load(path: str | Path = EP_PATH) -> dict:
    return yaml.safe_load(Path(path).read_text())


def fragility_index(features: dict[str, float]) -> dict:
    """Weighted mean of features (0..3 scale) mapped to [0,1]. Missing features are listed and weights renormalized."""
    used = {k: max(0.0, min(3.0, v)) for k, v in features.items() if k in WEIGHTS}
    wsum = sum(WEIGHTS[k] for k in used)
    idx = sum(WEIGHTS[k] * v / 3.0 for k, v in used.items()) / wsum if wsum else 0.0
    return {"index": idx, "missing": [k for k in FEATURES if k not in used], "coverage": wsum}


def classify_stage(fragility: float, speculative: float, drawdown_pct: float = 0.0, funding_stress: str = "normal",
                   displacement: bool = False) -> str:
    """Kindleberger-Minsky stage: displacement | boom | euphoria | distress | panic | none. Inputs are observable state, not forecasts."""
    if drawdown_pct >= 15 or funding_stress == "stress":
        return "panic"
    if fragility >= 0.6 and (drawdown_pct >= 5 or funding_stress == "watch"):
        return "distress"
    if fragility >= 0.6 and speculative >= 2.0:
        return "euphoria"
    if fragility >= 0.4:
        return "boom"
    return "displacement" if displacement else "none"


def analog_episodes(features: dict[str, float], k: int = 3, lib: dict | None = None) -> list[dict]:
    """Nearest historical episodes by weighted distance over shared features (similarity in (0,1])."""
    lib = lib or load()
    out = []
    for e in lib["episodes"]:
        shared = [f for f in features if f in e["features"]]
        if len(shared) < 4:
            continue
        d = math.sqrt(sum(WEIGHTS[f] * (features[f] - e["features"][f]) ** 2 for f in shared) / sum(WEIGHTS[f] for f in shared))
        out.append({"id": e["id"], "name": e["name"], "years": e["years"], "distance": d, "similarity": 1 / (1 + d), "lesson": e["lesson"],
                    "books": e["books"], "verified_facts": e["checked"]})
    return sorted(out, key=lambda x: x["distance"])[:k]


def history_context(features: dict[str, float], stage: str, lib: dict | None = None) -> dict | None:
    """Short context line (own paraphrase) for the report, with book refs. None when fragility is low."""
    lib = lib or load()
    fi = fragility_index(features)["index"]
    if fi < 0.5:
        return None
    a = analog_episodes(features, 1, lib)[0]
    text = (f"Fragility is elevated ({stage.replace('_', ' ')} stage). The closest historical analog is {a['name']} ({a['years'][0]}): {a['lesson']} "
            "Fragility raises tail risk but is a poor timing signal.")
    return {"text": text, "analog": a["id"], "refs": [f"[{b}]" for b in a["books"]], "stage": stage, "fragility": round(fi, 3)}
