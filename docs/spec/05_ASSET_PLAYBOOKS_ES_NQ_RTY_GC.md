# 05 — ASSET PLAYBOOKS (ES · NQ · RTY · GC)

Each playbook = what drives the instrument, how drivers transmit, regime-dependent signs, event sensitivities, typical traps (false alarms), cross-checks, and the checklist the engine/narrative must clear before publishing. Initial priors only; calibrate from data (file 08).

## Shared pre-flight checklist (all assets, every report)
1. Calendar scan: events inside window with importance and consensus; flag FOMC/CPI/NFP/PCE/ISM/GDP/auctions/Fed speakers/earnings of top weights.
2. Market-implied scan: what is priced? (Fed path, 2Y, 10Y real, breakevens, USD, VIX/vol term structure, credit spreads.) A bias is only interesting relative to what is priced.
3. What changed since the prior report (pillar deltas).
4. Regime state (quadrant, stock-bond correlation sign, policy regime).
5. False-alarm triage of the top 3 narratives (file 03 E).
6. Positioning/crowding dampener.
7. Data health: all critical series fresh at cutoff?
8. Counter-case written (strongest case for the opposite call) and its weight.

## NQ (Nasdaq-100, growth/long-duration, megacap-concentrated)
- **Primary drivers**: (1) real yields and term premium (long-duration cash flows); (2) megacap earnings/AI capex narrative and revisions; (3) liquidity (reserves, RRP/TGA, dollar liquidity); (4) Fed repricing, esp. front-end; (5) semiconductor/supply chain signals (memory, equipment, hyperscaler capex); (6) regulatory/tax/trade for megacaps.
- **Regime signs**: inflation-shock regime: hot inflation or strong wages → bearish via real yields. Growth-shock regime: weak data with falling yields can be neutral-to-bullish for NQ until credit widens; if HY OAS widens with falling yields → bearish. Reflation: strong growth + rising real yields = mixed; earnings revisions decide.
- **Overnight lens**: Asia tech (TSMC, SK Hynix, Samsung, Nikkei), Europe open, overnight moves in 2Y/10Y, DXY, JPY, semis ADRs, megacap after-hours earnings, supplier-earnings channel. Weight AI-supply-chain datapoints with the false-alarm test (is it new, is it priced?).
- **RTH lens**: 08:30 data surprise vs consensus, 10:00 data (ISM, JOLTS), Treasury auctions, megacap news, opening options flow, Fed speakers.
- **Weekly lens**: real-yield trend, earnings season calendar (megacaps), liquidity trend, ERP percentile, concentration risk, quarter-end/month-end flows.
- **Traps**: AI-bubble headlines as timing signal (CSS: bubbles are poor timing tools); single-day supplier datapoints; ignoring that NQ beta to real yields changes with valuation.
- **Cross-checks**: SOX/semis relative strength, 10Y real yield, DXY, VXN, megacap breadth, ES-NQ ratio.

## ES (S&P 500, broad earnings, balanced)
- **Drivers**: growth-earnings balance, Fed path, credit conditions, ERP, sector mix (tech ~30%+, financials, energy), buybacks, global growth, dollar.
- **Regime signs**: less duration-heavy than NQ; more sensitive to credit spreads and cyclical growth; energy shocks net negative via consumer/margin unless demand-driven.
- **Overnight**: global equity futures, rates, oil, geopolitical headlines (triage), after-hours earnings, Europe macro prints.
- **RTH**: US data surprises, Fed speakers, auctions, sector rotation, VIX term structure, dealer gamma regime (low weight, flagged).
- **Weekly**: macro event density, earnings revisions breadth, implied ERP, financial conditions, seasonality evidence only if supported in own data.
- **Traps**: confusing index level moves from megacap idiosyncrasy with macro; over-weighting one-day VIX moves.
- **Cross-checks**: equal-weight vs cap-weight, HY OAS, 2s10s, 10Y real, XLF/XLE relative.

## RTY (Russell 2000, small-cap, domestic, credit-sensitive, floating-rate debt)
- **Drivers**: front-end rates (2Y, SOFR path), credit availability (HY OAS, SLOOS, regional bank stress), domestic growth (ISM, claims, retail sales), small-business surveys (NFIB), financing costs, energy/commodity exposure, M&A/IPO appetite, steepening (benefits regional banks), dollar domestic tilt, Russell reconstitution flows.
- **Regime signs**: **most sensitive to rate cuts and credit improvement**; hot inflation lifting the front end = bearish; bull steepening on weak data = ambiguous (rate relief vs growth); credit spreads widening = strongly bearish; strong domestic data + stable yields = bullish.
- **Overnight**: lower-information session; weigh foreign-driven USD/yield moves, global risk, overnight credit; cap conviction (thin liquidity).
- **RTH**: 08:30/10:00 data, bank/regional headlines, rate sensitivity to 2Y moves, small-cap breadth.
- **Weekly**: Fed path, credit, claims trend, financial conditions, reconstitution calendar, earnings revisions for small caps, refinancing wall narratives (apply false-alarm test: slow-moving, priced?).
- **Traps**: equating "bad news = Fed cuts = good for small caps" without checking credit; ignoring unprofitable-company share and floating-rate debt; low-liquidity overnight noise.
- **Cross-checks**: RTY/ES ratio, KRE/regional banks, HY OAS, 2Y yield, NFIB, XRT/retail.

## GC (COMEX Gold; real-asset, monetary hedge)
- **Drivers (ranked)**: 10Y real yield (−), USD (−), central-bank purchases (+ structural), ETF flows (+/−), geopolitical and policy-credibility premium (+), positioning (COT; contrarian dampener), physical demand (China/India, Shanghai premium), inflation regime (+ when expectations unanchor), term premium driven by fiscal/independence worries (+).
- **Regime signs**: growth scare with falling real yields → bullish; hot inflation with real yields rising → can be bearish short-term even if inflation-hedge narrative says bullish; risk-off with USD up and real yields up → mixed; geopolitical spikes are usually short-lived unless accompanied by policy/real-yield shift (triage required).
- **Overnight lens**: Asia/London session is core for gold: Shanghai premium, PBoC reserve announcements, LBMA, Asian equity/risk tone, DXY and real yields; this is the most information-rich gold window.
- **RTH (COMEX day) lens**: 08:30 US data → real yields → gold; Fed speakers; auctions; USD.
- **Weekly lens**: real-yield trend, USD trend, central-bank buying data (WGC/IMF), ETF flow trend, COT, term premium/fiscal narrative, seasonality (own data only).
- **Traps**: "gold is a safe haven so war = up" without checking real yields; ignoring rolling model breakdown (flag when residual > 2σ); ignoring COMEX contract roll effects; GLD flows vs futures positioning mismatch.
- **Cross-checks**: TIPS 10Y, DXY, silver/gold ratio, copper/gold, miners (GDX), Shanghai Gold Exchange premium, gold lease rates.

## Cross-asset consistency rules (published set must be coherent)
- If the engine publishes bearish NQ, bearish ES and bullish RTY on the same window, the narrative must explain the divergence via distinct pillar exposure (e.g. "front-end relief, credit tight, megacap earnings risk"). If it cannot, downgrade conviction on at least one.
- GC bullish + NQ bullish simultaneously requires an explicit shared driver (falling real yields or weaker USD); otherwise flag for manual review.
- Maintain a nightly **consistency report** to the admin console (correlation of biases vs correlation of returns).
