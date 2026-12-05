# 08 Data Sources, Keys and Access

## Free sources to connect (priority order)
| # | Source | Replaces | Key / env var |
|---|---|---|---|
| 1 | FRED/ALFRED (vintages) | rates, spreads, dollar, term premium, consumer series | `FRED_API_KEY` (free) |
| 2 | U.S. Treasury FiscalData / daily curve CSV | par and real yield curves, auctions, TGA | none |
| 3 | NY Fed Markets API | SOFR, repo, RRP, SOMA, ACM term premium | none |
| 4 | BLS API, BEA API | CPI, jobs, GDP, PCE | `BLS_API_KEY`, `BEA_API_KEY` (free) |
| 5 | Cboe CSVs (VIX, VXN, RVX, GVZ) | implied moves for grading | none |
| 6 | CFTC COT | positioning dampener | none |
| 7 | EIA API | energy impulse | `EIA_API_KEY` (free) |
| 8 | federalreserve.gov (statements, minutes, SEP, speeches RSS) | Fed communication scoring | none |
| 9 | Crossref API + RSS feeds of the 29 research sources | research ingestion | none |
| 10 | Damodaran ERP, Shiller CAPE, S&P EPS files | valuation | none |
| 11 | Atlanta Fed GDPNow, NY Fed Nowcast | growth nowcasts | none |
| 12 | Alpha Vantage or Stooq | EOD prices/index levels | `ALPHAVANTAGE_API_KEY` |
| 13 | Anthropic API | narratives, counter-case, post-mortems | `ANTHROPIC_API_KEY` (paid) |

## Not free (decide and budget)
1-minute futures (Databento/Polygon/CME DataMine), consensus history (Trading Economics/Bloomberg ECO/LSEG), earnings revisions (I/B/E/S, FactSet), OPRA options history (Polygon/Databento/Theta Data).

## Sandbox network allowlist (for AI-assisted live testing)
See `05` section C for the domain list. Allowed by default in the sandbox: `github.com`, `api.github.com`, `raw.githubusercontent.com`, `pypi.org`, `registry.npmjs.org`, a few package mirrors. Everything else (Yahoo, CBOE CDN, FRED, Treasury, LSE, HuggingFace) was blocked.

## Datasets already used or available on GitHub (public)
`lambdaclass/options_portfolio_backtester` release `data-v1` (SPY/QQQ/IWM options + underlying parquet), `gar-c/OptionData` (SPX hive-partitioned parquet), `kovagent/curvekit` (Treasury par yields/SOFR parquet), `anahatsingh-ui/options-dataset-hist` (SPY/QQQ/IWM mirror). `jerehere/calcfi-open-data` and `philippdubach/options-data` returned 404.

## Environment variable summary
`FRED_API_KEY`, `BLS_API_KEY`, `BEA_API_KEY`, `EIA_API_KEY`, `ALPHAVANTAGE_API_KEY`, `ANTHROPIC_API_KEY`, SEC EDGAR User-Agent string (config). Keys only via Codespaces/GitHub secrets.
