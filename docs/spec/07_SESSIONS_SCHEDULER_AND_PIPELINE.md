# 07 — SESSIONS, SCHEDULER AND DAILY PIPELINE

## 1. Time handling
All scheduling in `America/New_York` with IANA tzdata; store UTC; DST-safe (test 2nd Sunday March and 1st Sunday November). Use CME holiday/early-close calendars from CME Group notices ingested into `calendar_day`; unit-test 10 historical holidays (Thanksgiving half-day, Good Friday with NFP, July 4 weekend, etc.).

## 2. Weekly rhythm (target times, configurable)
| Time (ET) | Job |
|---|---|
| Sun 12:00 | Refresh weekly data (CFTC Friday release already in, Fed balance sheet Thursday, ETF flows, earnings calendar); build weekly feature vector |
| Sun 15:00 | Weekly engine run, draft; 16:30 validators; 17:30 publish Weekly (ES, NQ, RTY, GC) |
| Sun 17:45 | Overnight report (Sunday-night Globex open) |
| Mon–Thu 16:30 | Prior-day outcome grading (Daily, RTH); post-mortems |
| Mon–Thu 17:30 | Evidence cutoff for Overnight; engine run; publish ~17:45 to 18:05 |
| Daily 06:00 | Refresh overnight data, Europe, Asia closes |
| Daily 08:25 | Pre-release snapshots begin for 08:30 events; consensus lock |
| Daily 08:30 to 08:35 | Event capture (actual, revisions, surprise_z), snapshot of rates/FX/futures reaction |
| Daily 08:45 | Evidence cutoff for RTH/NY AM; engine run; publish by ~09:10 |
| Daily 09:30 | RTH start; in-session monitor on |
| Daily 12:00 | NY AM sub-window closes (if enabled); grading |
| Daily 16:00/16:15 | RTH close; grading; post-mortem |
| Daily 08:30 (Fri) | Employment report days get special handling (see below) |
| Friday 17:00 | Weekly grading; weekly post-mortem |

Daily report: published with Overnight (draft Daily bias), **refreshed (version 2)** at the RTH publish if the engine output changed; Daily's window covers 18:00 prior to 17:00.

## 3. Event-day handling (FOMC, CPI, NFP, PCE, GDP, ISM)
- Pre-release report states both branches: "Hot print → X; in-line → Y; soft → Z" (derived from engine sensitivity), but still publishes a single bias with capped conviction.
- If the release happens inside the window, the engine re-runs at +2 minutes and +10 minutes after the release using actual surprise and the first market reaction; publish update only if material (section 8 of file 04).
- FOMC day: two checkpoints — statement (14:00 ET) and press conference (14:30 ET); RTH report is capped at Medium; post-FOMC update tagged "Fed decision update".

## 4. In-session monitor
Streams 1-minute data for the 4 instruments, 2Y/10Y, DXY, VIX, HY proxy (if available) and event feed; computes intra-window σ-moves; triggers material-change rule; writes `report_update` entries displayed under "Updates in this session".

## 5. Pipeline stages and gates (per report)
1. `GATE_DATA`: critical series fresh? (list per instrument in config). Fail ⇒ degraded mode (Low conviction, banner).
2. `FEATURES` → `ENGINE` → `EVIDENCE_PACKET` → `NARRATIVE` → `VALIDATE` → `PUBLISH` → `NOTIFY`.
3. Each stage emits metrics; any stage > 2x p95 triggers alert.
4. Idempotency: key `(instrument, horizon, window_start, version)`; safe to rerun; publish is a transaction.
5. Backfill mode: generate historical reports for a date range **using only point-in-time data**, tagged `synthetic_backfill=true`, excluded from live track record, included in research metrics.

## 6. Failure modes and responses
| Failure | Response |
|---|---|
| Data connector down | Fallback source if defined; else degraded mode; alert |
| LLM unavailable | Deterministic template narrative (flagged), publish on time |
| Engine exception | Hold, page operator; show "Delayed" card; never publish partial |
| Consensus missing | Use model-based expectation (flag), or omit surprise features and cap conviction |
| Holiday/early close mismatch | Prefer official CME notice; manual override in admin console |
| Clock skew | NTP monitoring; use server time authority |
| Duplicate publish | Prevented by unique key; second attempt becomes a no-op |

## 7. Notifications
Opt-in per asset/horizon: "NQ Overnight: Bearish (low) published", "RTH update: flipped to Neutral". Quiet hours setting. Rate-limit to avoid spam.

## 8. Infrastructure
Containerized; separate worker pool for pipeline; scheduler HA (leader election); staging environment replays a historical day end-to-end nightly; blue/green deploys; DB migrations backward-compatible.
