# 06 Tasks for the Developer (engineering backlog)

## Engineering rules inherited from the specs (binding)
1. Deterministic engine decides direction/conviction; LLM never does. 2. Point-in-time everything (`observed_at`, `released_at`, `ingested_at`, vintage). 3. Published reports immutable; changes = new version with change log. 4. No fabricated data; missing is not calm; label synthetic. 5. High conviction locked until calibrated. 6. No investment advice language. 7. Copyrighted book text never committed or displayed.

## Immediate
- Install, test, run (see 11). Push this package's content to GitHub; enable CI.
- Rebuild lost modules from `09` (T1-T11 first, then map). Write each module with its tests in the same commit; push after each.

## Data and infrastructure
- Verify and harden connectors (`connectors/sources.py`, `connectors/research.py`): live contract tests, schema-drift alarms, rate limits, retries, idempotency, raw payload hash.
- Replace SQLite with PostgreSQL/TimescaleDB (tables in spec file 02; DDL in `snapshot.py`, `store.py`, `ledger.py`, `macro_core/store.py` after rebuild).
- Orchestration (Prefect/Dagster) with SLO: 99% of reports within 5 min of target, 100% within 20 min or a visible "Delayed" state.
- Snapshotters: every 5 min pre-event and 60 s during events for consensus and market-implied pricing.
- Futures: continuous series with documented roll rule applied identically live and in backtest; replace `contracts.py` approximations with CME expiry/roll data.

## Engine and evaluation
- Replace synthetic-tuned `tau`, `s_ref`, `horizon_weights`, `betas` via walk-forward; lockbox; experiment log; deflated Brier tests.
- Implement the in-session monitor and +2/+10 minute event re-runs; hysteresis and <=3 updates/window already exist in `engine.should_publish_update`.
- Relative-call module (NQ vs ES vs RTY, gold vs equities) is spec'd but not built.
- Analog engine: connect to real feature history.

## Client
- Real-device performance and accessibility pass; offline cache of last 30 days; deep links by plain `#YYYY-MM-DD` hash only.
- Push notifications (opt-in per asset/horizon, quiet hours, rate limiting).
- Map renderer (spec in taskfiles; design notes in 09).

## Security and compliance
- Secrets in a vault; signed images; dependency audit; SSRF review of connectors; auth (single-user first, multi-user ready); audit log; backup/restore drill; license manifest completed per source.

## Optional C++ work (owner is a C++ developer)
- pybind11 kernels for rolling MAD/robust z and analog kNN after profiling; golden tests against the Python reference; keep pure-Python fallback.
