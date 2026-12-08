# BiasFeed: Handoff Package (START HERE)

Package date: 2026-11-26 (sandbox clock). Owner: quantitative developer (modern C++ background), works from a mobile phone. Delivered to: the owner's developer and the owner's assistant.

## What this package is
`BiasFeed_HANDOFF_PACKAGE.zip` contains:
| Path | What |
|---|---|
| `BiasFeed/` | The full git repository (all history) exactly as last pushed to https://github.com/nq-lang/BiasFeed (main @ `de05e6f`), plus this handoff documentation in `BiasFeed/docs/handoff/`. 147 automated tests pass, lint clean. |
| `taskfiles/` | Every task/spec file the owner supplied during the project (deduplicated), unmodified. |
| `reference_images/` | The owner's UI reference screenshots (NQ bias app, `IMG_1361-1365`) and map look references (`IMG_1688-1690`). |
| `screenshots/` | Screenshots of the live app captured in headless Chromium at phone size (390x844). |
| `README_FIRST.md` | Pointer to this file. |

## CRITICAL DISCLOSURE: some work was lost and is NOT in the zip
Two blocks of work were built and tested in the assistant's sandbox but were **never pushed to GitHub**. The sandbox was then reset, destroying them:
1. **Source-analysis modules T1-T11** (event ledger, positioning/forced-flow, cross-asset confirmation, prediction markets, rates/WIRP, inflation pipeline, oil risk premium, internals, path-risk event analogs, thesis scorecard, report-format changes). 163 tests passed at that point; this repo has 147.
2. **Global Macro Intelligence Map** (`macro_core` scoring library, map configs, geometry builder, `web/map.html` + `web/map.js`). Scoring library had 19 passing tests; the renderer had only been smoke-run once.

`09_LOST_UNPUSHED_WORK_REBUILD_GUIDE.md` records everything needed to rebuild both: file names, function signatures, formulas, config values, test expectations and design decisions. The original specs are in `taskfiles/` (`Bias-Feed-Source-Analysis-Task.md`, `Bias-Feed-Map-Intelligence-Task.md`). Treat both as **not started in this repo**.

## Reading order
1. `01_CONVERSATION_CONTEXT_AND_HISTORY.md` - the whole story, in order.
2. `03_COMPLETED_WORK.md` - what exists and works, with evidence.
3. `04_OPEN_TASKS_AND_ROADMAP.md` - what remains and how to proceed.
4. `05_TASKS_FOR_OWNERS_ASSISTANT.md` and `06_TASKS_FOR_DEVELOPER.md` - actionable lists per audience.
5. `07_KNOWN_ISSUES_ASSUMPTIONS_AND_RISKS.md` - read before trusting any number.
6. `02_ARCHITECTURE_AND_CODE_MAP.md`, `08_DATA_SOURCES_KEYS_AND_ACCESS.md`, `10_TASKFILE_INDEX.md`, `11_TERMINAL_RUNBOOK.md` - reference.

## 60-second quickstart
```
cd BiasFeed
pip install -e ".[dev]"
pytest -q                      # 147 passed
python -m biasfeed.serve 8000  # port opens instantly; warming page, full app in ~10 s
# open http://localhost:8000
```
In GitHub Codespaces the `.devcontainer` starts the server automatically and opens the preview on port 8000.

## The one-paragraph state of the product
BiasFeed publishes dated, immutable, hash-chained macro bias reports (Bullish/Bearish/Neutral + conviction + evidence) for ES, NQ, RTY, GC across four horizons (Overnight, RTH, Daily, Weekly). A deterministic engine decides direction and conviction; an LLM may only write text, validated against an evidence packet. Everything downstream of data ingestion is built and tested **on synthetic data** (clearly labeled). Real data connectors exist but have never run against live endpoints. Moving off synthetic data is the main remaining job (see `08_...` for the free API list).


> Update: see `12_RESUME_SESSION_STATUS.md` for the current state (T1-T11, macro_core and the map renderer are rebuilt and pushed).
