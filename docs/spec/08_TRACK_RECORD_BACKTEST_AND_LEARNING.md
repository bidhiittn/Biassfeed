# 08 — TRACK RECORD, BACKTESTING AND THE LEARNING LOOP

"Train and develop stronger biases over time" is implemented as **disciplined, point-in-time, walk-forward calibration and model governance**, not as ad-hoc fitting. Fine-tuning an LLM on price outcomes is explicitly out of scope: the quantitative engine learns; the LLM only narrates.

## 1. Outcome definitions (pre-registered; do not change retroactively)
- **Window return**: `ret = ln(P_close / P_open)` using the continuous roll-adjusted front-month series at the window's official open/close timestamps (Overnight: 18:00→08:30 ET; RTH: 09:30→16:00; NY AM: 09:30→12:00; Daily: 18:00→17:00 or settle-to-settle (choose one, document); Weekly: Sunday open→Friday settle).
- **Implied move** `M` = market-implied 1σ for the window (VIX/VXN/RVX/GVZ scaled by variance clock; fallback: trailing realized vol).
- **Neutral band** `ε = 0.25·M` (config). Grade:
  - Bullish call: **hit** if `ret > +ε`; **miss** if `ret < −ε`; **flat** otherwise.
  - Bearish call: mirror. Neutral call: **hit** if `|ret| ≤ ε`, **miss** if `|ret| > 1.0·M` (large move), else **flat**.
- Also record `MFE`, `MAE` (max favorable/adverse excursion), and `ret/M` (signed standardized return).
- Report two hit rates: **sign accuracy excluding flats** and **strict** (flats count as non-hits). Show both.

## 2. Metrics (computed nightly, stored, shown in Track record tab)
- Count, hit rate with **Wilson 95% interval**, average `sign(call)·ret/M`, information-ratio-like `mean/stdev` of that quantity, hit rate by conviction bucket (Low/Med/High), by horizon, regime, event-day vs normal day, month.
- **Calibration**: reliability curve (predicted `p_correct` vs realized), **Brier score**, log-loss, expected calibration error (ECE).
- **Baselines** (must beat or the model is not adding value): always-long (equities drift), prior-day-return sign, momentum (5d), coin flip, and a naive "rates-only" rule. Report relative skill `1 − Brier_model/Brier_baseline`.
- **Overlap-aware statistics**: Daily and Weekly windows overlap Overnight/RTH; use block bootstrap by week and report effective sample size.
- **Drawdown of hypothetical bias-following curve** (no costs, labeled illustrative).

## 3. Point-in-time backtest rules (zero tolerance)
1. Use **vintage data** (ALFRED realtime_start/end; BLS/BEA first-release values with later revisions kept separately). Features at time t see only the vintage published ≤ t.
2. **Consensus and market-implied pricing** must come from our own snapshots; for pre-launch history use paid historical consensus (Bloomberg ECO/Refinitiv/Trading Economics history) or exclude surprise features from the backtest and say so.
3. No survivorship in earnings revisions or index constituents (use point-in-time membership).
4. Futures roll rules defined and applied identically live and in backtest.
5. Transaction costs not modeled for bias accuracy; if simulating a curve, include slippage assumption table.
6. **Lockbox**: reserve the most recent 12 months as a never-touched holdout until a model is ready for promotion; once used, it is burned and a new lockbox is cut going forward.
7. Multiple-testing control: log every experiment; use deflated Sharpe/Brier tests or false-discovery-rate correction; prefer few hyperparameters, strong priors (doctrine signs), regularization.
8. Data snooping alarm: any improvement < 1 standard error of the bootstrap difference is not promoted.

## 4. Learning loop (what is actually learned, and how)
| Component | Learned? | Method | Guardrail |
|---|---|---|---|
| Normalization windows, decay half-lives | tuned | Walk-forward grid, expanding window | Bounded ranges; stability across folds |
| Sensitivity matrix β | shrink-estimated | Ridge/Bayesian with doctrine prior; regime-conditional | Sign-flip review flag; min effective n per cell |
| Horizon thresholds τ_h | tuned | Maximize calibrated expected value | Cap churn: neutral rate must stay within 25–55% |
| Conviction → probability | calibrated | Isotonic/Platt on OOS | Re-fit monthly; min n = 100 per bucket |
| Regime classifier | compared | Rules vs HMM; keep simpler if tie OOS | Stability of regime labels (min dwell time) |
| Event betas (surprise→return) | estimated | Event-window regressions by release, regime | Winsorize; require ≥ 40 events |
| Pillar weights by horizon | tuned | Constrained optimization (non-negative, sum to 1) | Max change per release ≤ 20% |
| Analog engine | non-parametric | k-NN on standardized features | Only past dates; report neighbor dispersion |
| Narrative quality | evaluated | Human review sample + validator stats | Does not affect direction |
| Error taxonomy | learned by humans/LLM | Post-mortems tagged (data surprise, regime shift, positioning squeeze, liquidity air pocket, false alarm that was real) | Quarterly review |

## 5. Model governance
- **Champion/challenger**: challenger runs in **shadow mode** (generates bias_runs, not published) for ≥ 60 trading days (and ≥ 200 graded windows total across horizons); promotion requires (a) better Brier with significance, (b) no worse in any major regime bucket, (c) calibration ECE ≤ champion, (d) approval logged by operator.
- **Version everything**: engine params, feature specs, code SHA, data vintages; reports store `model_version_id`.
- **Drift monitoring**: PSI on features, rolling hit-rate and Brier with CUSUM alerts; auto-degrade to Medium cap if calibration breaks (ECE > threshold for 20 days).
- **Kill switch**: halts publishing of High conviction labels.
- **No retroactive edits** to published reports or outcomes. Corrections are new versions with visible notes.

## 6. Research agenda (post-MVP, ranked)
1. Event-surprise betas by regime (CPI, NFP, FOMC), the highest-signal component.
2. Real-yield/USD/CB-demand gold model with failure flags.
3. Credit-sensitive RTY model: 2Y, HY OAS, SLOOS, NFIB.
4. Liquidity impulse (reserves/RRP/TGA) lead for NQ.
5. Text features: Fed communication diff scoring (ensemble of rule-based lexicon + LLM, validated against human labels).
6. Options-implied risk (skew, term structure) as conviction dampeners.
7. Nowcast ensemble improvements.

## 7. Track record integrity rules (user-facing trust)
Every published report appears; edits impossible; versions visible; synthetic backfills excluded from the live record and labeled; hypothetical curves labeled; methodology page explains grading and neutral band; sample sizes always displayed.
