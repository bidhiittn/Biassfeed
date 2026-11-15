# 10 — DATA SOURCES THE OWNER CAN ACQUIRE (and what to hand the assistant)

Legend: **F** = free, **FL** = free with limits, **P** = paid/licensed. Verify current terms, rate limits and redistribution rights before building (store a `license_manifest.yaml`). "PIT" = point-in-time/vintage support.

## A. Tier 1 — Build the spine first (mostly free, official)
| Need | Source | Access | Notes |
|---|---|---|---|
| Macro series + **vintages** | FRED and **ALFRED** (St. Louis Fed) | F, API key | ALFRED gives real-time vintages = PIT. Backbone for CPI, PCE, payrolls, claims, rates, spreads (ICE BofA OAS series), NFCI-type indexes |
| Treasury yields and real yields | U.S. Treasury "Daily Treasury Par Yield Curve / Real Yield Curve" | F | Daily curve, TIPS real yields; combine with FRED for history |
| Treasury supply and cash | Treasury FiscalData API (auctions, TGA, debt, refunding) | F | Auction results, tails, issuance calendar |
| Funding and Fed ops | NY Fed (SOFR, EFFR, repo/RRP ops, SOMA holdings, ACM term premium, SCE expectations, Staff Nowcast) | F | Term premium and expectations surveys central to P2/P3 |
| Fed documents | federalreserve.gov (FOMC statements, minutes, SEP/dots, Beige Book, H.4.1, speeches RSS) | F | Feeds communication-diff scoring and corpus |
| Jobs/prices | BLS API (CPI, PPI, employment, ECI, JOLTS), BEA API (GDP, PCE, personal income) | F | First-release and revisions; archive release notes |
| Nowcasts | Atlanta Fed GDPNow, wage tracker, business inflation expectations; Cleveland Fed inflation nowcast; Chicago Fed NFCI/CFNAI | F | Timely growth/inflation inputs |
| Positioning | CFTC Commitments of Traders (Legacy, Disaggregated, TFF) | F | Weekly; ES, NQ, RTY, GC coverage; contrarian dampener |
| Vol and sentiment | Cboe: VIX, VXN, RVX, GVZ, VVIX, SKEW, put/call, term structure CSVs | F/FL | Implied-move denominators and event risk |
| Valuation | Damodaran datasets (monthly implied ERP, multiples), Shiller CAPE, S&P Dow Jones Indices S&P 500 EPS/estimates files, Kenneth French factors | F | Implied ERP and valuation percentiles (P8) |
| Energy | EIA API (inventories, STEO, prices) | F | Inflation/energy impulse |
| Official filings | SEC EDGAR (XBRL company facts, 8-K, 10-Q/K) | F | Earnings fundamentals, megacap guidance |
| Global macro | ECB, BoE, BoJ, PBoC statistical portals; OECD (CLI), IMF (IFS, COFER), World Bank, BIS | F | Policy rate differentials, global liquidity, CB gold reserves (IMF IFS) |

## B. Market data (needed for outcomes, intraday windows and implied moves)
| Need | Options | Notes |
|---|---|---|
| CME futures (ES, NQ, RTY, GC) 1-minute and daily, history, settlements, roll data | **Databento** (CME Globex, historical + live, pay-as-you-go), CME DataMine (official), Barchart, Polygon (futures add-on), Interactive Brokers API (needs funded account), Nasdaq Data Link bundles | P (Databento/CME for quality). Required for grading. Store continuous series with documented roll rule |
| Equity indices, ETFs, sector/megacap prices | Polygon, Tiingo, Alpha Vantage (FL), Stooq (F, EOD), IEX-based vendors | Daily/EOD acceptable for features; intraday only if needed |
| FX/DXY and global rates | FRED (daily), OANDA/Polygon FX, Stooq; broker feeds | DXY is ICE-owned; vendors vary |
| Options-implied data (skew, implied moves, gamma) | Cboe DataShop, OPRA via vendors (Polygon, Databento OPRA), SqueezeMetrics (DIX/GEX), SpotGamma | P. Dealer-gamma metrics are model-dependent; low weight, labeled |
| MOVE index | ICE BofA MOVE via Bloomberg/Refinitiv or some vendors | P; fallback: realized Treasury vol |
| Gold-specific | LBMA prices (via ICE; some via Nasdaq Data Link), CME COMEX warehouse/delivery reports, SPDR GLD/iShares IAU holdings (issuer sites), World Gold Council (Gold Demand Trends, CB statistics; some free, some membership), Shanghai Gold Exchange premium (vendor or manual) | Central-bank purchase data lags; use WGC/IMF |

## C. Consensus, calendar, and "what was priced" (critical and hardest to get historically)
| Need | Options | Notes |
|---|---|---|
| Economic calendar + consensus | Trading Economics API, Finnhub economic calendar, FXStreet, Econoday, Investing.com (ToS restricts scraping), Bloomberg ECO / LSEG | FL/P. **Start snapshotting live from day 1**; history of consensus is rarely free |
| Fed path (market-implied) | CME FedWatch (web/API; API licensed), compute yourself from fed funds and SOFR futures (Databento) | P/FL. Prefer computing yourself for PIT control |
| Treasury breakevens | FRED (T10YIE, T5YIFR), Treasury real yield curve | F |
| Prediction-market odds on macro events | Kalshi API, Polymarket API | FL; supplementary |

## D. Fundamentals and revisions (NQ/ES/RTY earnings pillar)
S&P Dow Jones Indices EPS spreadsheets (F), SEC EDGAR XBRL (F), Financial Modeling Prep / Finnhub / Zacks / Alpha Vantage earnings estimates (FL/P), **LSEG I/B/E/S or FactSet** (P, gold standard for revisions and PIT estimates), Yardeni Research charts (reference), company IR calendars. For RTY: Russell/FTSE reconstitution calendar (F), NFIB Small Business Optimism (F), Fed SLOOS (F), KRE/regional bank balance-sheet data (FDIC call reports F).

## E. Flows, liquidity and alternative data
ICI weekly fund flows (F), ETF flows from issuers (F), EPFR (P), Fed H.4.1 reserves/RRP/TGA (F), BoJ and ECB balance sheets (F), Google Trends (F), Truflation/PriceStats (P/FL, inflation nowcasts), Indeed Hiring Lab (F), Redbook retail (FL), Chicago Fed (F), homebuilder/mortgage data (MBA, Freddie Mac PMMS F), shipping/freight (Freightos, Baltic indices FL/P), AAII sentiment (F), CNN Fear and Greed (derived; avoid scraping).

## F. News, text and geopolitics (for event detection and triage, not for sentiment-chasing)
Official RSS: Fed, Treasury, BLS, BEA, ECB, BoJ, White House, USTR. GDELT (F) for global event/news graph; ACLED (F/FL) for conflict events; Alpaca/Benzinga/NewsAPI-style feeds (P/FL); Reuters/Bloomberg/Dow Jones (P, licensed; display restrictions). Use these only to **detect** events; the false-alarm filter decides whether they matter.

## G. What to hand the assistant on day 1 (checklist)
1. API keys: FRED/ALFRED, BLS, BEA, EIA, SEC (user-agent), Treasury (no key), a futures market-data vendor key, a calendar/consensus vendor key.
2. Decision: futures data vendor (Databento recommended for quality-to-cost) and consensus vendor.
3. Access list of any institutional terminals (Bloomberg/LSEG) the owner has: determines whether PIT consensus history is available.
4. The nine books (already provided) plus FOMC/Fed document archive back to 2008 (assistant can fetch).
5. Preferences: bias windows, neutral band ε, publication times, notification settings.
6. Budget ceilings per data vendor and LLM spend; compliance review of licenses.

## H. Minimum viable data set (to ship MVP in weeks, not months)
FRED/ALFRED + Treasury curves + NY Fed (SOFR/term premium/nowcast) + BLS/BEA + CFTC + Cboe vol + Damodaran ERP + EIA + one futures vendor (1-minute + daily) + one calendar/consensus API with **live snapshotting**. This supports P1–P7, parts of P8–P9, and outcome grading. Add I/B/E/S-class revisions, options-implied (OPRA) and historical consensus later.

## I. Data-quality rules
- Record `released_at` vs `observed_at`; use release timestamps from official calendars, not from vendor delivery time.
- Keep revisions; never overwrite history.
- Unit-test unit conversions (percent vs decimal), seasonal adjustment flags, and base-year changes.
- Cross-check key series between two sources daily (e.g. Treasury vs FRED yields) and alert on divergence.
- Store raw payload hash; support full re-parse.
