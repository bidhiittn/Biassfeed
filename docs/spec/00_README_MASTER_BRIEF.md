# 00 — MASTER BRIEF: Macro Bias App (ES · NQ · RTY · GC)

> READ THIS FIRST. Then read files 01 to 10 in order. Every file is binding unless marked "recommended".

## 1. Mission
Build a mobile-first app that publishes, for each of four CME futures — **ES (S&P 500), NQ (Nasdaq-100), RTY (Russell 2000), GC (Gold)** — a fresh, dated, fundamentals-and-macro-driven **directional bias** for each trading window, with a **conviction rating**, the **main idea**, the **evidence for and against**, and a permanent **archive** so any past report can be reopened by date, and graded against what the market actually did.

The product's edge is **context before conviction**: every bias must be traceable to central-bank policy, rates / yield curve / real yields, inflation, growth and labor, liquidity, credit and financial conditions, the dollar, positioning, earnings/valuation, and event risk. It must say "low conviction" or "neutral" often and honestly. It is **not** a signal-spam product.

## 2. What the user can see (summary of the product)
- Bottom bar: one tab per asset, stacked horizontally: **ES | NQ | RTY | GC** (optionally a leading "Today" overview tab and a "Research" tab).
- Inside an asset: horizon selector **Overnight | RTH | Daily | Weekly**, tabs **Brief | Track record**, and a **date selector** that opens any previous report.
- Each report shows: date, session window and New York clock, bias (Bullish / Bearish / Neutral), conviction (Low / Medium / High plus numeric), main idea, key reasons, evidence and risks, what changes the view, calendar of events inside the window, "prepared at / evidence cutoff" stamps, version history, and (after the window closes) the graded outcome.
- UI reference: the user supplied 10 screenshots of an existing NQ-bias app (dark and light themes). Match the information architecture, not the branding. Details in file 01.

## 3. Horizons and windows (all times America/New_York; config-driven, never hard-coded)
| Horizon | Window | Publish (target) | Notes |
|---|---|---|---|
| Overnight | 18:00 (prior session day) to 08:30 next day | ~17:45 to 18:05, evidence cutoff 17:30 | Asia and London flows, foreign CB/data, Treasury overnight, pre-US-data positioning |
| RTH (US cash session) | 09:30 to 16:00 (optional sub-window "NY AM" 09:30 to 12:00) | ~08:45 to 09:10 (after 08:30 data) | Equity index futures; for GC use configurable COMEX day window (default 08:20 to 13:30) |
| Daily | Full trade date 18:00 prior day to 17:00 | with the Overnight report and refreshed pre-RTH | Aggregates both sessions into one macro call |
| Weekly | Sunday 18:00 to Friday 17:00 | Sunday ~15:00 to 17:30 | Multi-day regime call; mid-week revision log |

Rules: use the CME holiday and early-close calendar (store it, do not guess); handle DST transitions; weekend reports are weekly only; no fabricated reports on holidays (publish "Market closed" cards).

## 4. Non-negotiable principles
1. **Deterministic engine first, language model second.** Direction, score and conviction come from a versioned, testable quantitative engine (file 04). The LLM only writes the narrative from a structured evidence packet and may not change the call or invent a number (file 06).
2. **Point-in-time integrity.** Every datapoint stored with `observed_at`, `released_at`, `ingested_at` and vintage. No look-ahead in backtests (file 08). Consensus and market-implied pricing are snapshotted by us from day 1, because they cannot be reconstructed later.
3. **Immutability.** A published report is never edited. Updates create a new version with a visible change log. Archives are append-only and hash-chained.
4. **Calibration over cleverness.** "High conviction" must empirically mean what it says (calibration curves, Brier score, by-bucket hit rates, Wilson intervals). Show the track record with all reports, including misses.
5. **Evidence discipline.** Every claim in a report maps to an `evidence_item` with source, timestamp and value. Unverifiable claims are rejected by validators.
6. **False-alarm filter.** Before a bearish or bullish narrative is allowed to drive conviction, classify it as noise / strain / systemic using the framework in file 03 (Carlsson-Szlezak and Swartz). Headlines do not equal macro risk.
7. **Honest uncertainty.** Neutral and low conviction are first-class outputs. Volatility-adjusted: a call on an FOMC or CPI morning is capped unless the engine has specific edge.
8. **Not investment advice.** Footer and onboarding disclaimer on every report; no position sizing, no entry/stop instructions inside bias reports.

## 5. Deliverables
Backend services, database, ingestion connectors, bias engine, narrative generator, scheduler, API, mobile-first client (PWA or native), evaluation/backtest service, admin console (publish/hold/override log), monitoring, docs, tests. Details in files 01 to 09. Data inventory in file 10.

## 6. Build order (milestones; details and acceptance criteria in file 09)
- M0 Foundations: repo, CI, config, calendar service, schema.
- M1 Data spine: FRED/ALFRED, Treasury, NY Fed, BLS/BEA, CFTC, market data, snapshotters.
- M2 Feature store and factor library.
- M3 Bias engine v1 (rules + sensitivity matrix) with unit tests.
- M4 Report generator, validators, immutable store, API.
- M5 Client UI (Brief, date archive, asset tabs).
- M6 Scheduler, in-session updates, notifications.
- M7 Evaluation: outcomes, track record tab, calibration.
- M8 Learning loop (walk-forward, champion/challenger), hardening, launch.

## 7. Glossary
- **Bias**: directional expectation over the window (Bullish, Bearish, Neutral).
- **Conviction**: calibrated confidence the realized window return has the stated sign beyond the neutral band; bucketed Low / Medium / High.
- **Evidence cutoff**: timestamp after which no data may influence this version.
- **Neutral band**: |return| below a fraction of the market-implied move (file 08).
- **Pillar**: a macro driver family scored by the engine (file 04).
