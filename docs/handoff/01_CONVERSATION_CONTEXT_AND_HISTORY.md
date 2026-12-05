# 01 Conversation Context and History (chronological, complete)

## Who and how
- Owner: quant analyst/researcher/developer, deep in quantitative finance and modern C++, works **only from a mobile phone**.
- Stated working preferences: act quietly, results first then discussion of what could be done; later "respond with the files only"; wants screenshots of progress; wants free data sources where possible; updates only at the end of a session in very short form (50 words) for some phases.
- The assistant (Claude) ran in a Linux sandbox with Python, git, pytest, headless Chromium (via npm `@sparticuz/chromium`), and a restricted network allowlist (see 08).

## Phase 1: Data compilation for Black-Scholes repricing (first requests)
Goal: end-of-day options chains (SPX, SPY, ES, XSP, NDX, QQQ, NQ, GLD, GC, OG), intraday 0DTE snapshots (SPX, NDX, ES, NQ), 1-minute futures OHLCV (ES, NQ, GC, CL), packaged as zip for the owner's Black-Scholes code. Fields: strike, expiry, call_put, bid, ask, iv, open_interest, volume, underlying_close, dividend_yield, risk_free_rate; normalized lowercase_underscore names.
What happened:
- Yahoo Finance, CBOE CDN, FRED, LSE API and HuggingFace were **unreachable** from the sandbox (egress allowlist, not bot protection). The GitHub MCP connector returned 401, later 403 on writes.
- Delivered from reachable sources: SPY/QQQ/IWM 2022-2025 from `lambdaclass/options_portfolio_backtester` release `data-v1` (20.8M rows); SPX 2024-06-03..2025-03-13 from `gar-c/OptionData` (4.1M rows); 91-day Treasury par yield from `kovagent/curvekit` as `risk_free_rate`; trailing-365d cash-dividend yield computed from the underlying files (IWM source has no dividends: treat as unknown).
- Three zip versions were produced (`EOD_Quant_Data_Pack.zip`, `EOD_Quant_Pipeline.zip`, `..._v2.zip`, `..._v3.zip`). They live in the assistant's outputs folder, not in this package (hundreds of MB).
- Not delivered: NDX, GLD, XSP, OG, ES/NQ/GC chains, intraday snapshots (needs Polygon/ThetaData/Barchart key), futures 1-minute (owner said they already have it), VIX term structure, leveraged-ETF AUM. Reasons and network requirements are in 08.
- Data caveats the developer must know: deep ITM IVs of 2-3 in sources; some crossed quotes (~0.001-0.014%); SPX `implied_r_parity/implied_q_parity` are junk at short tenor; 6.5% of SPX rows have iv=0.

## Phase 2: BiasFeed product spec (files 00-10) and the build
The owner supplied a 11-file spec (`taskfiles/00..10`) for a mobile-first macro bias app: asset tabs ES|NQ|RTY|GC, horizons Overnight/RTH/Daily/Weekly, Brief + Track record tabs, date archive, immutable hash-chained reports, deterministic engine first and LLM only narrates, point-in-time integrity, honest uncertainty, calibration over cleverness, "High" conviction locked until calibration data exists. Reference UI = 5 screenshots (`reference_images/IMG_1361-1365`).
The assistant built, on **synthetic data**, in this order (all pushed):
1. M0 foundations: calendar (rule-based CME/NYSE holidays + override file), windows (DST-safe), config, CI example.
2. Engine v1 (`engine.py` + `config/engine.yaml`), grading (pre-registered), evaluation (Wilson, Brier, ECE, block bootstrap, shuffle/permutation tests, baselines), governance (champion/challenger, CUSUM, PSI), consistency rules, store (append-only hash chain), validators, snapshot store, connectors (FRED/ALFRED, Treasury, NY Fed), pipeline, admin, API, client UI (mobile-first), serve.
3. Synthetic world (seeded) with a small known edge so evaluation code can be validated; calibration (isotonic) and High-conviction lock verified.
4. Backend data layer: ingestion with raw payload archive, vintage-aware observations and availability lags, feature store from series map, LLM client (Anthropic Messages API, key from env only), analysis service (counter-case, post-mortem, Fed diff; cached; budgeted).
5. UI polish; screenshots from headless Chromium; ticker search bar with derived/indicative/not-covered resolution; coverage requests; Research tab.
6. Codespaces: `.devcontainer`, instant-bind server with "warming up" page, restart-supervised start script.
7. Central-bank/Fed/consumer/economic-data analysis modules, 29-source research ingestion pipeline (stages 1-4, mechanism library, asset report schema, weekly audit), financial-history layer (Kindleberger/Minsky stages, episodes, fragility dampener), local knowledge base (FTS5) of the owner's books with paraphrase guard.

## Phase 3: Owner's later task files
- `Bias_Feed_Macro_Ingestion___Analysis_Prompt.md`: the 29-source research pipeline spec (implemented: registry, parsers, stages 1-4, asset report, audit; **feeds never run live**).
- `Bias-Feed-Source-Analysis-Task.md`: tasks T1-T11 derived from a reference-source analysis (event ledger, positioning, cross-asset, prediction markets, rates, inflation, oil, internals, event analogs, scorecard, report format). **Implemented in the sandbox, 11 modules + tests, then LOST (unpushed)**. See 09.
- `Bias-Feed-Map-Intelligence-Task.md`: Global Macro Intelligence Map spec (three visual themes from reference images `IMG_1688-1690`, asset-driven intensity, filter tables, country panel, regimes, spillovers, scoring library). **Phases 0-2 partially built then LOST (unpushed)**. See 09.
- Books supplied for the knowledge base: Kindleberger (*Manias, Panics, and Crashes*), Sorkin (*Too Big to Fail*), Chancellor (*The Price of Time*), Lowenstein (*When Genius Failed*). Text was indexed locally only; **copyrighted text is never committed**. Facts used in `config/episodes.yaml` were verified against the books where marked `checked`.

## Phase 4: GitHub access saga
- The MCP connector was read-only (403 on writes) for a long time. The owner supplied a fine-grained PAT in chat; pushes worked via `git -c http.extraheader=...` (token never stored in the repo). PAT lacked `workflow` scope, so CI lives at `docs/ci.yml.example` (copy to `.github/workflows/ci.yml` after granting the scope).
- **Security:** the PAT and an LSE API key were pasted in plain chat. Both must be revoked/rotated (see 05).
- Last successful push: `de05e6f` on main. Everything after it was never pushed.

## Phase 5: The reset
During the map build (headless screenshot step) the sandbox connection dropped and the sandbox was reset: `/home/claude` (the working repo, caches, geometry, built assets) was wiped. Recovered by cloning GitHub at `de05e6f`. Uploaded task files and prior outputs survived.

## Decisions and rationale worth remembering
- Direction/conviction are deterministic; the LLM can never change them (spec principle 1) and every narrative passes validators with a deterministic template fallback.
- Neutral and Low are first-class outputs; High is locked until 100 graded High-bucket calls exist.
- Missing data is never zero-filled; it is reported (`missing`, `has_data=false`, "no data").
- No fabricated data: synthetic content is labeled `[SYNTHETIC]` and `synthetic: true`; exposure/graph priors are labeled `prior_v0`.
- Bubbles are poor timing tools: financial-history fragility only dampens bullish conviction, never sets direction.
- Copyright: books stay local; the app only shows paraphrase and refs; verbatim n-gram guard enforced.
