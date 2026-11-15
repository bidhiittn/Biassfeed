# 02 — SYSTEM ARCHITECTURE AND DATA MODEL

## 1. Recommended stack (assistant may substitute; justify in an ADR)
- **Services**: Python 3.12 (FastAPI) for ingestion, features, engine, narrative; optional **C++23 kernels via pybind11** for heavy backtest loops, rolling statistics and analog search (the owner is a C++ quant developer; keep kernels behind a clean interface, pure-Python fallback required).
- **Storage**: PostgreSQL 16 + TimescaleDB (time series, point-in-time tables), object store (S3-compatible) for raw payloads and Parquet snapshots, Redis for queues/cache.
- **Orchestration**: Prefect or Dagster (DAGs with retries, SLAs, backfills). Cron-only is acceptable for M0.
- **Client**: React + TypeScript PWA (mobile-first), installable; or React Native if native push is required. Charts: lightweight (uPlot/ECharts).
- **LLM**: provider-agnostic adapter; structured output (JSON schema) only.
- **Observability**: OpenTelemetry, Prometheus/Grafana, Sentry, structured logs with `report_id`/`run_id`.

## 2. Service map
1. **Connectors**: one module per source (file 10) with a common interface `fetch(since) -> RawBatch`; store raw payload + parsed rows; idempotent; rate-limit aware; schema-drift alarms.
2. **Calendar service**: economic events (time, importance, consensus, prior, revision), central-bank meetings, Treasury auctions, earnings of index heavyweights, CME holidays/early closes, options expiries (monthly, quarterly, VIX), index rebalances (Russell reconstitution), quarter-end.
3. **Snapshotters** (critical): every 5 minutes pre-event and every 60 s during events, store market-implied pricing (fed funds futures, SOFR futures, OIS, 2Y/10Y, ES/NQ/RTY/GC, VIX, DXY, TIPS breakevens) and consensus. This builds the proprietary dataset that powers honest backtests later.
4. **Feature store**: derives point-in-time features (z-scores, changes, surprises, curve spreads, real yields, term premium, credit spreads, FCI, positioning percentiles, earnings revisions, ERP).
5. **Bias engine**: versioned model; inputs = feature vector at evidence cutoff; outputs = pillar scores, composite, direction, conviction, probability, contributions, invalidation triggers.
6. **Narrative generator**: builds evidence packet, calls LLM, validates, renders report JSON.
7. **Publisher**: validates, signs, writes immutable report, fan-out (API cache, push).
8. **Evaluator**: after window close compute outcome, update track record and calibration tables.
9. **Admin console**: hold/publish, view engine inputs, override with mandatory reason (override recorded and visible as such), data health dashboard.

## 3. Core tables (names indicative)
```
instrument(id, symbol, root, venue, tick, multiplier, roll_rule, session_template_id)
session_template(id, instrument_id, horizon, start_local, end_local, tz, notes)
calendar_day(date, venue, is_open, early_close_local, notes)

series(id, source, source_code, name, unit, frequency, seasonal_adj, revision_policy)
observation(series_id, obs_date, value, realtime_start, realtime_end, ingested_at, raw_ref)   -- vintage aware
market_tick_bar(instrument_id, ts, o, h, l, c, v, oi, bar_type)                                 -- 1m and daily
event(id, name, country, release_ts, importance, series_id, consensus, prior, actual, revised_prior, surprise_z, source)
consensus_snapshot(event_id, captured_at, consensus_median, consensus_low, consensus_high, n)
market_implied_snapshot(captured_at, item, value)                                               -- OIS/FF futures/probs, breakevens...
feature(name, as_of_ts, instrument_id NULL, value, spec_version)

model_version(id, created_at, git_sha, params_json, status[champion|challenger|retired])
bias_run(id, instrument_id, horizon, window_start, window_end, evidence_cutoff, model_version_id,
         composite, direction, conviction_score, p_correct, contributions_json, inputs_hash)
evidence_item(id, bias_run_id, pillar, polarity, weight, source, source_ts, value_json, text_claim)
report(id, bias_run_id, version, status, published_at, supersedes_id, content_json, content_hash, prev_hash)
report_update(report_id, ts, trigger, delta_json)
outcome(report_id, window_open_px, window_close_px, ret, ret_vs_implied, mfe, mae, grade[hit|miss|flat], graded_at)
calibration_bucket(model_version_id, horizon, bucket, n, hits, brier_sum, updated_at)
override_log(report_id, user, ts, reason, before_json, after_json)
```
Indexes: (instrument_id, horizon, window_start desc); observation (series_id, obs_date, realtime_start). Retention: raw payloads forever (cheap), reports forever.

## 4. Report JSON contract (client and generator share this; version it)
```json
{
 "schema": "report.v1",
 "report_id": "uuid", "version": 1, "status": "published",
 "instrument": "NQ", "contract": "NQZ2026",
 "horizon": "overnight|rth|daily|weekly", "subwindow": "ny_am|null",
 "trade_date": "2026-09-23",
 "window": {"start":"2026-09-22T18:00:00-04:00","end":"2026-09-23T08:30:00-04:00","tz":"America/New_York"},
 "prepared_at":"...", "evidence_cutoff":"...",
 "bias":"bullish|bearish|neutral",
 "conviction":{"label":"low|medium|high","score":37,"p_correct":0.56,"bucket_n":41},
 "main_idea":"...", "key_reasons":[{"pillar":"rates","text":"...","evidence_ids":["..."]}],
 "support":[...], "counter":[...], "invalidation":[...],
 "events":[{"ts":"...","name":"...","importance":"high","consensus":"...","prior":"...","sensitivity":"..."}],
 "why_this_window":"...", "change_since_prior":[...],
 "model":{"engine":"v1.3.2","narrative":"n1.1","data_health":"ok|degraded"},
 "hash":"sha256...", "prev_hash":"sha256..."
}
```

## 5. API (REST, JSON, ETag caching)
- `GET /v1/reports?instrument=NQ&horizon=overnight&date=2026-09-23` (latest version) and `.../versions`
- `GET /v1/reports/{id}` · `GET /v1/calendar?date=...&instrument=...`
- `GET /v1/trackrecord?instrument=&horizon=&from=&to=&bucket=`
- `GET /v1/overview` · `GET /v1/health` · `POST /v1/devices` (push token) · auth via passkey or magic link (single user at first; design for multi-user).

## 6. Security and compliance
Secrets in a vault; per-source license manifest (what we may store, display, redistribute: file 10); no vendor data shown raw to end users unless the license permits; PII minimal; signed container images; audit log; backup/restore tested; kill-switch to halt publishing.

## 7. Reliability targets
Publish SLO: 99% of scheduled reports within 5 minutes of target, 100% within 20 minutes or a visible "delayed" state. Degraded mode: if a critical series is stale, engine caps conviction at Low and the report shows a data-health banner. Idempotent scheduler, exactly-once publish via report key `(instrument, horizon, window_start)`.
