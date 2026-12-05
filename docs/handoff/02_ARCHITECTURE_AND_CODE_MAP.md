# 02 Architecture and Code Map (state of GitHub main @ de05e6f)

Python 3.12, dependency-light (`pyyaml` only at runtime), SQLite stores (schemas portable to PostgreSQL/Timescale), vanilla-JS client, WSGI API. C++23/pybind11 kernels are a planned optimization (rolling MAD/robust z, analog kNN) behind existing pure-Python interfaces.

## Data flow
connectors -> raw payload archive + vintage observations (`ingest.py`, `snapshot.py`) -> features (`features.py`) -> deterministic engine (`engine.py`) -> evidence packet -> narrative (template or LLM adapter) -> validators -> immutable store (`store.py`) -> API (`api.py`) -> client (`web/index.html`). After the window closes: grade (`grading.py`) -> ledger -> calibration (`calibration.py`) -> track record (`evaluation.py`) -> governance (`governance.py`).

## Modules (`src/biasfeed/`)
| Module | Purpose |
|---|---|
| `cmecal.py` | Holidays/early closes by rule (`rule_based_unverified`) + `config/calendar_overrides.yaml` for official CME notices. |
| `windows.py` | Overnight (18:00 prev -> 08:30), RTH (09:30-16:00, NY AM, GC 08:20-13:30), Daily (18:00-17:00), Weekly (Sun 18:00-Fri 17:00); DST-safe via zoneinfo. |
| `schedule.py` | Job rhythm per file 07 (calendar aware). |
| `contracts.py` | Front-month symbol and roll dates (approximation). |
| `engine.py` | Pure engine: robust z (point-in-time), decay, regime-selected sensitivity matrix, composite S, direction by horizon threshold, conviction (agreement, regime clarity, event damper, fragility dampener, data quality), caps, invalidations, hysteresis. Config `config/engine.yaml`. |
| `grading.py` | Pre-registered grading (neutral band = 0.25 x implied move), implied move from vol indices, Wilson, Brier, log-loss, ECE, reliability. |
| `evaluation.py` | Track record by label/horizon/regime/event-day, calibration metrics, block bootstrap, baselines, shuffle and permutation honesty tests. |
| `governance.py` | Promotion check (Brier gain > 1 SE, ECE not worse, no regime regression, shadow >= 60d, >= 200 windows), CUSUM, PSI. |
| `consistency.py` | Cross-asset coherence rules (file 05). |
| `calibration.py` | Isotonic (PAV) conviction -> P(sign correct). |
| `store.py` | Append-only SQLite hash chain with UPDATE/DELETE triggers; exactly-once publish by key. |
| `validators.py` | Grounding, numeric match, cutoff, direction words, banned content, length, freshness, disclaimer, copied-doctrine (verbatim n-gram). |
| `narrative.py` | Template writer + `LLMNarrative` adapter; system prompt verbatim from file 06. |
| `pipeline.py` | Orchestration: features -> engine -> packet -> narrative -> validate -> publish -> grade -> calibrate; shadow mode; kill switch; optional analyst (adversarial counter-case) and KB. |
| `ledger.py` | bias_run / outcome / override_log / flags / coverage requests. |
| `admin.py` | Operator override with mandatory reason codes (logged), kill switch. |
| `api.py`, `serve.py` | WSGI REST + static; `serve.py` binds instantly and shows a warming page while synthetic data builds. |
| `export.py` | Client payload (reports, calendar dots, track record, registry, research block). |
| `instruments.py` | Ticker registry (~60) and search; resolution: covered / derived (tracks, inverse, leveraged) / indicative (correlated) / not_covered. |
| `ingest.py`, `features.py`, `snapshot.py` | Raw archive, vintage-aware observations with availability lags, health/data quality, PIT driver construction, consensus/market-implied snapshot store. |
| `connectors/` | `sources.py` FRED/ALFRED, Treasury par/real curve, NY Fed SOFR; `research.py` RSS/Atom, Crossref, HTML listing parsers. Pure parsers, fixture-tested. **Never run live.** |
| `llm.py`, `analysis.py` | Anthropic client (key from `ANTHROPIC_API_KEY` only; retries; format errors); counter-case, post-mortem, Fed diff with caching and budget. |
| `fed.py`, `central_banks.py`, `consumer.py`, `econ.py` | Taylor-rule family and policy gap, FF-futures implied path, hawk/dove lexicon + statement diff, SEP dots; net liquidity, funding stress, stance, carry-unwind flag; consumer health composite; surprise z, Sahm rule, Estrella-Mishkin, curve moves, inflation regime. |
| `sources.py`, `research.py`, `asset_report.py`, `audit.py`, `synth_research.py` | 29-source registry (A:10, B:7, C:9, D:3; #29 has 4 sub-sources), mechanism library (`config/mechanisms.yaml`, 22 mechanisms), 4-stage pipeline, asset report + validator, weekly audit. |
| `triage.py`, `analog.py`, `history.py`, `kb.py` | False-alarm filter, k-NN analogs, Kindleberger/Minsky stages + fragility index (`config/episodes.yaml`, 10 episodes), local FTS5 knowledge base. |
| `synth.py` | Seeded synthetic world (drivers AR(1), regimes, events, prices with a modest known edge). |

## Config (`config/`)
`engine.yaml` (drivers, pillars, horizon weights, betas, thresholds: **synthetic-tuned placeholders**), `series_map.yaml`, `mechanisms.yaml`, `episodes.yaml`, `doctrine.yaml`, `license_manifest.yaml` (to be completed), `calendar_overrides.yaml`.

## API (WSGI, JSON, ETag)
`GET /v1/health`, `/v1/reports?instrument&horizon&date`, `/v1/reports/versions`, `/v1/dates`, `/v1/calendar`, `/v1/trackrecord`, `/v1/overview`, `/v1/bootstrap`, `/v1/search?q=`, `/v1/research?asset_class=`, `/v1/research/audit`, `/v1/data/health`, `GET|POST /v1/coverage-requests`.

## Client (`web/index.html`, single file)
Bottom nav Today/ES/NQ/RTY/GC/Research; horizon pills; Brief/Track record; date picker with bias dots; chips (Upcoming/active/complete/archived); report card with accordion (why this window, opposing case, what would change it, key reasons, events, change since prior, historical context); search bar; Research tab (bias meter, causal chain, citation list, falsification, alerts); dark/light. Works from `/v1/bootstrap` or embedded `window.DATA`.

## Tests (`tests/`, 147 pass)
engine, calendar/windows, grading, store/validators, connectors/snapshot, synthetic pipeline, eval/governance/admin/API/schedule, data/LLM, search/API/serve/devcontainer, research (29 sources), macro analysis (Fed/CB/consumer/econ), history/KB, integration (drivers, fragility, doctrine guard).
