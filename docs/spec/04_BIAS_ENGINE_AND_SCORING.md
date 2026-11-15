# 04 — BIAS ENGINE AND SCORING (deterministic core)

Goal: map a point-in-time macro state to `{direction, composite, conviction, p_correct, contributions, invalidations}` per `(instrument, horizon, window)`. Versioned (`engine vX.Y.Z`), unit-tested, reproducible from `inputs_hash`.

## 1. Pillars (each scored in [−1, +1], where + = bullish for the *instrument*)
| # | Pillar | Representative features (see file 10 for sources) |
|---|---|---|
| P1 | Policy and Fed path | Δ market-implied path (FF/SOFR futures, OIS) vs 1d/5d ago; policy_gap_bp vs Taylor variants; hawk-dove communication delta; speaker calendar |
| P2 | Rates and curve | Δ2Y, Δ10Y, Δ10Y real, Δbreakeven, term premium Δ, 2s10s and 3m10y regime (bull/bear steepener/flattener), auction tails, MOVE |
| P3 | Inflation | Surprise z of CPI/PCE/PPI components, supercore trend, 5y5y, UMich/SCE expectations, wage trackers, energy impulse, inflation regime flag |
| P4 | Growth and labor | Surprise z (NFP, claims, ISM, retail sales, GDP), GDPNow/NY Fed nowcast revisions, claims trend, PMI new orders |
| P5 | Liquidity | Δ(reserves + ON RRP − TGA), SOFR-IORB, QT pace, Treasury issuance calendar, bank reserve proxies, global liquidity (BoJ/ECB/PBoC) |
| P6 | Credit and financial conditions | HY/IG OAS Δ, NFCI/ANFCI, STLFSI, SLOOS, small-bank stress (for RTY), VIX term structure |
| P7 | Dollar and global | DXY/real-rate-diff Δ, USDJPY, CNH, global yields, oil, EM stress |
| P8 | Earnings and valuation | Forward EPS revisions breadth, implied ERP percentile, earnings-yield minus real 10Y, megacap earnings windows, guidance tone |
| P9 | Positioning and flows | CFTC percentiles (contrarian dampener only), ETF flows, CTA/vol-control proxies, dealer gamma regime (low weight), buyback blackout, month/quarter-end flows |
| P10 | Geopolitics and event risk | Triaged by false-alarm filter (file 03 E); event density in window; scheduled binary events |

Gold has an adapted pillar set (file 05): real yields dominate (P2), central-bank demand and ETF flows replace P8, policy credibility enters P1/P10.

## 2. Normalization
- Each raw feature → `z = clip((x − median_L)/ (1.4826·MAD_L), −3, 3)` over lookback L (default 504 trading days, config), computed **only from data available at the evidence cutoff**.
- Event surprises: `surprise_z = (actual − consensus) / σ_surprise,36m`. Use consensus snapshot taken before release.
- Decay: pillar signals decay by horizon half-life `h` (Overnight 6h, RTH 4h, Daily 1d, Weekly 3d) so stale news fades: `w_t = 0.5^{(t_now − t_obs)/h}`.

## 3. Sensitivity matrix (instrument × pillar)
Start with **priors from doctrine** (signs and rough magnitudes), then *shrink-estimate* from data (ridge or Bayesian linear model with prior mean = doctrine). Never let data flip a doctrine sign without a manual review flag.

| Pillar | NQ | ES | RTY | GC |
|---|---|---|---|---|
| P1 hawkish repricing | −− | − | −− | − |
| P2 real yield ↑ | −−− | −− | −− | −−− |
| P2 breakeven ↑ (growth-neutral) | − | − | − | +/0 |
| P2 term premium ↑ | −− | −− | −−− | +  (if credibility/debt-driven) |
| P3 hot inflation surprise | −− | − | −− | −/+ (regime-dependent; real-yield channel usually wins) |
| P4 strong growth surprise | +/− (regime) | + | ++ | − (real-yield channel) |
| P5 liquidity ↑ | ++ | + | + | + |
| P6 credit stress ↑ | −− | −− | −−− | + (haven) |
| P7 USD ↑ | − | − | 0/+ (domestic tilt) | −− |
| P8 revisions ↑ | ++ | ++ | ++ | n/a |
| P9 crowded long (extreme) | dampen | dampen | dampen | dampen |
| P10 risk-off geopolitics | − | − | − | ++ |
Signs marked "regime" must be set by the **regime classifier** (below), not hard-coded.

## 4. Regime classifier (inputs to sign flips)
Two simple, auditable axes plus an optional HMM:
- Growth impulse G (nowcast + claims trend + ISM orders z) vs Inflation impulse I (3m annualized core, expectations z).
- Quadrants: `Goldilocks (G+, I−)`, `Reflation (G+, I+)`, `Stagflation (G−, I+)`, `Deflation scare (G−, I−)`.
- **Stock-bond correlation regime** from rolling 60d sign: positive ⇒ inflation/rates-shock regime (good-news-is-bad-news for NQ on growth+inflation prints); negative ⇒ growth-shock regime (bad data bullish yields, bearish equities if credit widens).
- **Policy regime**: easing, on hold, tightening, QT/QE; **data-dependence** state: market trades on inflation vs labor (estimate via event-window regressions).
Regime output selects the sensitivity-matrix variant used for surprises.

## 5. Composite and direction
`S = Σ_k β_{inst,k}(regime) · w_k(horizon) · pillar_k`, with horizon weights (config):
- Overnight: emphasize P2, P7, P1, P10 (foreign data, Asia/London moves); P8, P5 low.
- RTH: emphasize scheduled events (P3, P4 surprises), P2, P1; P9 modest.
- Daily: balanced across P1–P8 plus event-density dampener.
- Weekly: emphasize structural pillars (P1, P3 persistence, P4 trend, P5, P6, P8), plus calendar density; P10 only if `systemic`.
Direction: `bullish if S ≥ +τ_h`, `bearish if S ≤ −τ_h`, else `neutral`, where τ_h is horizon threshold tuned to maximize calibrated expected value on walk-forward data (initial 0.20, 0.18, 0.15, 0.12 for ON, RTH, Daily, Weekly).

## 6. Conviction (0–100) and probability
`conviction = 100 · clip( |S|/S_ref · A · R · D · Q , 0, 1)` where
- **A (agreement)**: fraction of weighted pillar mass on the same side as S (0..1), plus penalty if top-2 pillars disagree.
- **R (regime clarity)**: 1 − regime_entropy (stable regime ⇒ higher).
- **D (event/density damper)**: 0.5 to 1.0; 0.5 on FOMC/CPI/NFP window unless the surprise already printed before cutoff.
- **Q (data quality)**: 1.0 healthy; ≤0.6 if a critical series is stale/missing.
Labels: Low <40, Medium 40–69, High ≥70 (initial; re-bucket by calibration so each label has its empirical meaning).
**Probability**: fit isotonic regression (or Platt) mapping conviction/S to realized `P(sign correct | outside neutral band)` using walk-forward out-of-sample data; show `p_correct` and `n` to the user. Until n ≥ 100 per bucket, show "calibrating (n=…)" and cap labels at Medium.
**Hard caps**: (i) conflicting hawk/dove event ahead inside window ⇒ max Medium; (ii) degraded data ⇒ Low; (iii) first 60 reports of any new model ⇒ max Medium; (iv) never High for Overnight when major data lands at 08:30 unless pre-released.

## 7. Contributions and explainability
Return per-pillar contribution `c_k = β·w·pillar_k` and per-feature top-5. The narrative must reference these ids. Provide `counterfactuals`: "If 10Y real yield were unchanged, S would be X". Produce **invalidation triggers** automatically: for the top-2 pillars, the feature move that would flip sign of S (e.g. 2Y +7bp, DXY +0.5%, HY OAS +12bp), expressed in time-window context.

## 8. Updates inside a window
Material-change rule: re-run when (a) a scheduled event prints, (b) any monitored feature moves > 1.5σ_intra, (c) a Fed-speaker/communication event is classified material, (d) data-health changes. If direction flips or conviction label changes ⇒ publish version n+1 with `change_since_prior`; else append a quiet "No material in-session development" note (as in the reference app). Rate-limit updates (default ≤ 3 per window) to prevent flip-flopping; require hysteresis (flip only if |S| crosses opposite threshold by margin m).

## 9. Relative-call module (optional, v1.1)
Cross-sectional bias for NQ vs ES vs RTY (growth/duration vs size/credit) and gold vs equities, derived from the differences in β·pillar vectors; used only as supporting text ("NQ weaker than ES because real-yield beta higher and the day is rate-driven").

## 10. Engineering requirements
Pure functions on a `FeatureVector` object (typed); config in YAML with schema validation; model registry with champion/challenger; golden-file tests with frozen historical states; property tests (monotonicity: higher hot-CPI surprise cannot raise NQ composite in inflation-shock regime); runtime < 1 s per run; optional C++ kernel for rolling MAD/robust z and analog nearest-neighbor search.
