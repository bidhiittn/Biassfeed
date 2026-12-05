# 05 Tasks for the Owner's Assistant (non-code)

## A. Security (today)
- [ ] Revoke GitHub PAT `github_pat_11B6...` (posted in chat) and any other token ever pasted. Rotate the LSE key (`lse_live_...`). Rule: secrets only as environment variables / Codespaces secrets, never in chat or files.
- [ ] Create the new PAT (Contents: write, Workflows: write, repo-scoped).

## B. Accounts and keys to create (free unless stated)
Provide as env vars (names in 08): FRED (`FRED_API_KEY`), BLS (`BLS_API_KEY`), BEA (`BEA_API_KEY`), EIA (`EIA_API_KEY`), Alpha Vantage (`ALPHAVANTAGE_API_KEY`). SEC EDGAR needs only a contact User-Agent string. Anthropic API (`ANTHROPIC_API_KEY`, paid per use) when LLM narration is switched on.
Decisions needed: futures data vendor (Databento suggested) and consensus/calendar vendor (Trading Economics, Finnhub or Bloomberg ECO if the owner has a terminal); monthly budget ceilings for data vendors and LLM spend.

## C. Network access for the AI sandbox (only if you want the assistant to test connectors live)
Allow these domains in the Claude sandbox network settings: `api.stlouisfed.org`, `home.treasury.gov`, `markets.newyorkfed.org`, `api.bls.gov`, `apps.bea.gov`, `api.eia.gov`, `www.federalreserve.gov`, `api.crossref.org`, `cdn.cboe.com`, `www.cftc.gov`, `query1.finance.yahoo.com`, `api.londonstrategicedge.com`, `londonstrategicedge.com`, `huggingface.co`, `etfdb.com`, plus the research-source sites in `src/biasfeed/sources.py`. Without this the connectors can only be tested in the developer's Codespace.

## D. Data the owner holds that unblocks work
- Upload existing futures data (ES, NQ, GC, CL; 1-minute OHLCV, ideally 1-2 years with roll dates).
- If a Bloomberg/LSEG terminal is available: export historical consensus for CPI, NFP, PCE, ISM, FOMC (point-in-time consensus history is otherwise unavailable and makes surprise features unbacktestable).
- Provide the nine original books (MIS, BER, GLI, CSS, BKM, DAM, KOL, ROS, HAL) as PDFs for **local** indexing only.

## E. Verification tasks that need a human
- [ ] Verify the VIX one-day-spike table (transcribed from a partly cut-off screenshot) against Cboe data.
- [ ] Verify each URL in the 29-source registry opens and what it publishes.
- [ ] Review exposure priors (`prior_v0`) and graph weights used by the map/universe (once rebuilt) and replace with vendor data when available.
- [ ] Decide disputed-territory labeling policy for the map (default: de facto control, neutral labels).
- [ ] Confirm product copy and the disclaimer text with whoever owns compliance.

## F. Operating tasks once live
- [ ] Review the admin override log weekly; any override needs a reason code.
- [ ] Review the weekly self-audit (broken scrapers, missed drops, category imbalance) and open tickets.
- [ ] Never promote a challenger without the promotion checklist (06 / 04 item 14).
