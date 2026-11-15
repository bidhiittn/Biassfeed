# BiasFeed

Macro bias service for ES, NQ, RTY, GC. Deterministic engine first, language model only narrates; point-in-time data;
immutable hash-chained reports; "High" conviction locked until calibration data exists. Specs live in `docs/spec/`
(add the task files 00-10 there).

## Status: foundation complete on SYNTHETIC data (107 tests)
Real data connectors exist but are unverified live; everything downstream runs end to end on `biasfeed.synth`.

| Layer | Modules |
|---|---|
| Time | `cmecal.py` (holidays, early closes, overrides, provenance), `windows.py`, `schedule.py`, `contracts.py` |
| Data | `connectors/` (FRED/ALFRED, Treasury, NY Fed), `snapshot.py` (consensus + market-implied, as-of lookups), `synth.py` |
| Engine | `engine.py` + `config/engine.yaml`, `triage.py`, `analog.py`, `calibration.py` (isotonic) |
| Reports | `narrative.py` (template + LLM adapter with fallback), `validators.py`, `store.py` (append-only chain), `pipeline.py` |
| Evaluation | `grading.py`, `evaluation.py` (track record, baselines, block bootstrap, shuffle/permutation), `governance.py` (promotion, CUSUM, PSI), `consistency.py` |
| Data backend | `ingest.py` (raw archive, vintage-aware observations, health), `features.py` + `config/series_map.yaml` (point-in-time drivers), `snapshot.py` |
| LLM | `llm.py` (Anthropic client, key from `ANTHROPIC_API_KEY` only), `analysis.py` (counter-case, post-mortem, Fed diff; cached, budgeted), narrative adapter |
| Ops/API | `admin.py` (overrides, kill switch), `api.py` (WSGI REST + ETag), `serve.py` |
| Client | `web/index.html` (mobile-first: Today + ES/NQ/RTY/GC, horizon pills, Brief/Track record, date calendar with bias dots, accordion sections, dark/light) |

## Run
```
pip install -e ".[dev]" && pytest -q
python scripts/build_demo.py          # synthetic data -> web/demo.html (self-contained) + web/demo_data.json
python -m biasfeed.serve 8000         # live API + client on synthetic data
```

## LLM
`export ANTHROPIC_API_KEY=...`; `Pipeline(world, narrator=LLMNarrative(narrative_complete(AnthropicClient())), analyst=AnalysisService(client, db))`.
The model writes text and flags a counter-case; direction/conviction stay deterministic and every output passes validators (fallback: template).

## Known gaps (next)
- Connectors untested against live endpoints; calendar is rule-based until CME notices are loaded into `config/calendar_overrides.yaml`.
- `tau` / `s_ref` / betas are synthetic-tuned doctrine priors: re-tune walk-forward on real point-in-time data.
- No real LLM provider wired (adapter + validator-gated fallback ready), no in-session intraday monitor, no push, no knowledge-base ingestion.
- Futures vendor, consensus vendor and API keys needed (see spec file 10).
