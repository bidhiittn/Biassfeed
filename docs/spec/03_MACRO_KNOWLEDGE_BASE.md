# 03 — MACRO KNOWLEDGE BASE (book-mapped, to be encoded in engine rules, prompts and the Research tab)

The owner supplied nine texts. This file converts them into **machine-usable doctrine**. The assistant must (a) ingest the books for retrieval (chunk by chapter, keep citations to chapter/section), (b) implement the formulas and rules below as engine features, and (c) use the doctrine in the narrative prompts. Do not quote long passages in the product (copyright); paraphrase and cite chapter titles.

Corpus map:
| Code | Book | Primary use |
|---|---|---|
| MIS | Mishkin, *The Economics of Money, Banking and Financial Markets* | Rates, yield curve, central bank mechanics, asset pricing, FX, AD/AS, Phillips curve |
| BER | Bernanke, *21st Century Monetary Policy* | Fed reaction function, QE, forward guidance, framework, independence |
| GLI | Gliner, *Global Macro Trading* | Cross-asset relationships, OIS/FRA/curve, central bank communication, data releases, position-sizing discipline, back-tests and analogs |
| CSS | Carlsson-Szlezak and Swartz, *Shocks, Crises, and False Alarms* | Risk triage (false alarm vs real), cycles, stimulus, inflation regime, rates, debt, bubbles, geopolitics, dollar |
| BKM | Bodie-Kane-Marcus, *Investments* 13e | Bond math, CAPM/APT, EMH, equity valuation, futures pricing, options, performance |
| DAM | Damodaran, *Investment Valuation* 4e | Implied equity risk premium, discount rates, growth, relative valuation |
| KOL | Koller et al., *Valuation* 8e | ROIC and growth, DCF, value drivers, inflation effects |
| ROS | Ross, *A First Course in Probability* 10e | Conditional probability, Bayes, distributions, LLN/CLT, Markov chains |
| HAL | Halmos, *Naive Set Theory* | Rigor for formal definitions (state spaces, partitions of sessions/regimes, orderings) — low direct relevance |

## A. Monetary policy and central banks (MIS ch. on Fed, money supply, policy tools, conduct of policy; BER all parts; GLI ch. 11)
1. **Reaction function**: policy rate responds to inflation gap and output/employment gap (Taylor-rule family). Implement 3 variants (Taylor 1993, balanced-approach, inertial) and compute the *gap between the market-implied path and the rule-implied path* as a feature (`policy_gap_bp`). Large positive gap = market too dovish vs rule = hawkish-repricing risk.
2. **Forward guidance and communication** (BER, GLI): classify each Fed communication (statement redline diff, SEP/dots, minutes, press conference, speeches) on hawk-dove scale and on **change vs prior** (the surprise is the diff, not the level). Weight chair and vice-chair > voters > non-voters; weight communications made in blackout-adjacent windows lower.
3. **Balance sheet / QE / QT** (BER, GLI): track SOMA runoff pace, reserves, ON RRP, TGA. Liquidity impulse = Δ(reserves + RRP − TGA) smoothed; scarce reserves raise funding-stress risk (SOFR-IORB spread, repo spikes).
4. **Zero lower bound, liquidity trap, impossible trinity** (GLI 11, MIS): when ZLB binds, forward guidance and QE dominate; sign of equity response to "good news" can flip depending on whether the market fears tightening.
5. **Independence and regime** (BER last part): treat credible-independence erosion as a term-premium and gold driver (higher term premium, weaker USD hedge, stronger gold).
6. **Other central banks** (GLI 11): BoJ (yield-curve control history, carry unwind risk for global equity vol), ECB, BoE, PBoC (gold reserve disclosures, RRR cuts). Features: policy-rate differentials, JGB 10Y moves, USDJPY realized vol.
7. **Policy transmission** (MIS): rates → financial conditions → demand with lags; encode lag structure in weekly bias (weeks to months) vs overnight (minutes to hours: only surprises matter).

## B. Yield curve, bond markets, rates (MIS term structure and risk structure; BKM bonds and duration; GLI 9)
- **Expectations + term premium**: `y10 = avg expected short rate + term premium`. Features: NY Fed ACM term premium, 10Y real yield (TIPS), 10Y breakeven = nominal − real.
- **Decompose every rate move** into (Δ real yield, Δ breakeven). Equities (esp. NQ) and gold respond differently: *real-yield-driven* selloffs are bad for NQ and bad for gold; *breakeven-driven* (inflation scare) hurts duration equities but can help gold; *term-premium-driven* long-end selloffs hit NQ and RTY, can lift gold if debt/independence fears dominate.
- **Curve shapes**: 2s10s, 3m10y (Estrella-Mishkin recession predictor), 5s30s, 2Y vs fed funds (market expecting cuts/hikes), forward rates, FRA/OIS (GLI 9). **Bull/bear steepener/flattener** four-way classification as a regime feature. Inversion un-inverting via *bull steepening* (front-end rally on weakness) is historically more recession-linked than via bear steepening.
- **Duration and convexity** (BKM): approximate equity-like duration of NQ; convert Δy to expected price impact for the *rate-sensitivity beta* per asset (estimated, not assumed; file 04).
- **Risk structure** (MIS): credit spreads (HY OAS, IG OAS), flight to quality, liquidity premium. Widening HY OAS with falling yields = growth scare; widening with rising yields = supply/term-premium shock.
- **Funding markets** (GLI 9): SOFR, EFFR, SOFR-IORB, CP/FRA-OIS; spikes warn of liquidity stress. Treasury auction tails (10Y, 30Y) as supply-demand shock features.
- **Fed funds futures / SOFR futures / OIS** → market-implied probabilities of next meeting move and terminal rate. Surprise measure: Δ(implied path) around event windows.

## C. Inflation (MIS Phillips curve; GLI 12; CSS inflation chapters)
- Decompose CPI/PCE: core goods, shelter (lagged, use market-rent leading indicators), supercore (core services ex-housing), energy, food. Inflation **regime**: CSS argues breaking an inflation regime is hard and the economy may live with an *upside bias*; implement a regime flag (`inflation_regime ∈ {anchored, upside-biased, unanchored}`) from expectations surveys (UMich 5-10Y, SPF, NY Fed SCE), breakevens (5y5y), wage trackers (Atlanta Fed, ECI), and persistence of supercore.
- Expectations anchoring matters more than a single print: single-print surprises matter for the *window* (overnight/RTH) but conviction for *weekly* must weight persistence.
- Energy shock treatment: supply-driven energy spike = stagflationary (bearish equities, bullish gold usually); demand-driven = growth-positive. Use EIA inventories, OPEC+ decisions, geopolitical risk index.

## D. Growth, labor, cycles (MIS AD/AS, IS-LM; GLI 12; CSS cyclical chapters)
- Indicators by timeliness: weekly (jobless claims, Redbook, ADP weekly, GDPNow nowcast), monthly (NFP, JOLTS, ISM, retail sales, industrial production), quarterly (GDP, ECI). Use **nowcasts** (Atlanta Fed GDPNow, NY Fed Staff Nowcast) as inputs.
- **Surprise z-score** = (actual − consensus) / σ_surprise where σ is the trailing 36-month standard deviation of surprises for that release. Convert to asset impact using *regime-conditional* betas (good news can be bad news when the market fears tightening).
- **How cycles die / how recoveries happen** (CSS ch. 3 to 4): cycles end from imbalances and policy error rather than by age; check for excess (credit, inventory, housing, capex), a financial accelerant, and policy tightening bite. Do not call "recession" from one weak datapoint; require breadth (claims trend + ISM new orders + yield-curve dynamics + credit).
- Sahm-rule-style triggers (3m avg unemployment vs 12m low) as a *flag*, not a call.

## E. Triage framework: shock vs crisis vs false alarm (CSS — mandatory pre-filter)
For every narrative proposed as a driver (tariffs, debt, AI bubble, dollar "death", geopolitical flare, banking wobble, "stimulus fails"), the engine and prompt must run a 5-question test and tag it `false_alarm | strain | systemic`:
1. Is there a transmission channel to *earnings, rates, or financial conditions* within the window horizon? Quantify.
2. Is the magnitude large relative to the economy and relative to buffers (household/corporate balance sheets, bank capital, policy space)?
3. Is the channel already priced (check market-implied: curve, spreads, vol, positioning)?
4. Does a policy backstop exist and is it credible/timely (BER: toolkit and independence)?
5. Is it **new information** vs recycled headline (novelty and persistence score)?
Only `systemic` or large `strain` can move conviction; `false_alarm` items are listed under "risks considered, discounted".
Topic notes from CSS to encode: stimulus is compulsive and tactical stimulus often sputters; higher-but-healthy rates; debt threat is real but slow-moving (do not use as intraday driver); bubbles can be lived with and are poor timing tools; trade effects are often smaller than headlines; dollar-death calls are repeatedly false alarms; technology/productivity boosts need timing and sizing (relevant to NQ narrative about AI capex).

## F. Valuation and equity risk premium (MIS equity valuation; BKM equity valuation and EMH; DAM; KOL; GLI 8)
- **Gordon growth / DDM**: `P = D1/(r − g)`; sensitivity of P/E to Δr is why real yields dominate NQ. Duration of equities ≈ 1/(r − g).
- **Implied ERP** (Damodaran monthly implied ERP from consensus cash flows): feature `erp_implied` and 5y percentile. High ERP = cushion; low ERP + rising real yields = fragility.
- **Earnings yield minus real 10Y** (Fed-model style) as relative valuation gauge; caution (BKM/DAM): it is a relative gauge, not a timing tool; never use alone.
- **Value drivers** (KOL): ROIC vs growth; margin sustainability; AI capex return questions for NQ; interest-coverage and floating-rate exposure for RTY (a large share of Russell 2000 debt is floating).
- **Earnings revisions breadth**, forward EPS growth, guidance tone, mega-cap concentration (NQ/ES top-10 weight), buyback blackout windows, earnings calendar.
- **EMH and its limits** (BKM): macro news is mostly priced; edge comes from (i) surprise relative to *market-implied* expectations, (ii) regime-conditional response, (iii) flow/positioning asymmetries, (iv) liquidity-window effects. Report text must never imply the market ignores known info.
- **Risk premia and CAPM/APT** (BKM): decompose index return into market, rate, credit, inflation, dollar, momentum, size, quality factors; use for NQ vs ES vs RTY relative-call logic (growth/duration vs size/credit).

## G. Futures, options, cross-asset (BKM futures and options; GLI 3, 4, 5, 8, 10)
- **Cost of carry**: `F = S·e^{(r−q)T}`; basis, roll, contango/backwardation (GLI 10 for commodities; for gold: carry plus lease rate). Make continuous contract series roll-adjusted (ratio or panama; document choice).
- **Implied move**: daily 1σ ≈ `VIX/√252` (SPX), VXN for NQ, RVX for RTY, GVZ for GC; overnight/RTH implied share via variance-clock (overnight ≈ 25 to 35% of daily variance for equity indices; estimate empirically). Used as the **neutral band** and for event-day risk scaling.
- **Dealer gamma/vanna and expiry effects**: treat as *flow modifiers* with low weight and explicit "model-dependent" label (data from SqueezeMetrics/SpotGamma/Cboe if licensed).
- **Cross-asset relationships** (GLI 4): equities vs yields vs USD vs commodities correlations are regime-dependent; compute rolling 60d correlation matrix and flag **correlation regime breaks** (stock-bond correlation sign flip is a first-class regime variable: positive in inflation-shock regimes, negative in growth-shock regimes).
- **Technical/positioning context** (GLI 5): CFTC COT (leveraged funds, asset managers, managed money in gold), trend/MA filters as *context only* and **crowd/contrarian extremes** as a conviction dampener, never as a driver of direction in a *macro* bias (keep product identity).
- **Seasonality/cycles**: month-end/quarter-end rebalancing, turn-of-month, FOMC-drift, pre-holiday, options expiry; low weight, shown only when statistically supported in our own data.

## H. FX and the dollar (GLI 7; MIS FX chapters; CSS dollar chapter)
- USD as global funding and safe-haven currency; real rate differentials (US vs G10), terms of trade, flows. `dxy_20d_change`, `usd_real_rate_diff`, JPY and CNH special features. Strong USD tightens global financial conditions (bearish for multinational earnings, gold), but CSS cautions against dollar-collapse narratives.

## I. Commodities and gold (GLI 10; MIS; CSS)
- Gold drivers ranked: (1) 10Y real yield (inverse), (2) USD (inverse), (3) central bank net purchases (structural bid; PBoC and EM CB announcements), (4) ETF flows (GLD, IAU holdings), (5) geopolitical and policy-credibility risk premium, (6) positioning (COT managed money), (7) physical (India/China demand, Shanghai premium, LBMA lease rates, COMEX registered stocks). Beware breakdowns: gold's real-yield beta weakened during heavy central-bank buying regimes, so estimate the relationship in *rolling windows* and **flag model failure** when residual > 2σ for >10 days.
- Energy: EIA inventories, OPEC+, term-structure shape, crack spreads; feeds inflation and RTY (energy weight) and equity risk premium via stagflation channel.

## J. Probability, statistics, rigor (ROS, HAL, GLI ch. 2 to 3)
- **Bayesian updating**: posterior odds = prior odds × Π likelihood ratios; use for combining pillar signals only when likelihood ratios are estimated from our own labeled history; otherwise use bounded linear score (file 04).
- **Binomial/Wilson intervals** for hit rates; effective sample size accounting for overlapping windows (Weekly and Daily overlap Overnight/RTH) — use block bootstrap by week.
- **Law of large numbers / CLT** caveats: heavy tails; use robust stats (median, MAD, winsorize at 1%/99%) for surprises.
- **Markov regime models**: 3-state hidden Markov on (growth, inflation, vol) as one regime-detector candidate; compare to simple rule-based quadrants; keep the simpler if equal OOS.
- **Process discipline from GLI ch. 2**: rules for taking losses, objectivity and bias, risk/reward, Sharpe/Sortino/drawdown, stress tests. In our context: pre-register the model; no post-hoc rewriting of reports; keep a "bias log" of overrides.
- **Analog engine** (GLI ch. 3): nearest-neighbor on standardized macro feature vectors → distribution of subsequent window returns; display "closest 10 analog dates" in Evidence for transparency (no look-ahead: only dates before the as-of).
- HAL: define sets precisely (the set of all trading sessions S; partition by horizon; relation "window A ⊆ window B" for nesting daily ⊃ overnight, RTH). Use these definitions in schemas and tests so aggregations are well-defined.

## K. Knowledge-base ingestion tasks
1. Convert each book to chaptered text (OCR if needed), chunk 400 to 800 tokens with overlap, metadata `{book, chapter, section, page}`.
2. Build a retrieval index; the narrative generator may retrieve up to 5 chunks per report as *background doctrine* but must paraphrase and cite `[MIS ch.x]`.
3. Maintain a `doctrine.yaml` of the rules above (id, statement, conditions, applies_to, source) so the engine and QA can reference rule ids in evidence items.
4. Add Fed primary sources to the corpus (FOMC statements, minutes, SEP, Beige Book, speeches), Treasury Refunding statements, BLS/BEA release notes; refresh automatically.
