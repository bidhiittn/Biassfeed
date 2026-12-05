# 03 Completed Work (pushed, verified)

Verification at handoff: fresh clone of `nq-lang/BiasFeed` main -> `pytest -q` = **147 passed**, `ruff check .` clean.

## Product core (all on synthetic data)
- Deterministic engine with regime-conditional sensitivities, horizon thresholds, conviction caps (neutral<=Medium, event ahead<=Medium, degraded data=Low, first 60 reports<=Medium, High locked until 100 graded High calls, Overnight with 08:30 data<=Medium, kill switch), invalidation triggers, hysteresis.
- Immutable hash-chained report store; exactly-once publishing; tamper detection test.
- Report pipeline with validators and deterministic fallback; LLM adapter ready (needs `ANTHROPIC_API_KEY`).
- Pre-registered grading and a full evaluation suite. On a 2.5-year synthetic backtest: sign accuracy rose with conviction (Low 0.59, Medium 0.65, High 0.70), neutral rate ~45%, ECE ~0.05, shuffled-label test collapsed to 0.50, permutation p ~0.002. Meaning: the evaluation code can recover a planted edge; it says nothing about real markets.
- Champion/challenger promotion logic; drift monitors.
- Admin override with reason codes; kill switch.

## Data backend
Raw payload archive (hash-deduped), vintage-aware observations with availability lag, health/staleness -> data quality factor, PIT feature builder driven by `config/series_map.yaml`, consensus and market-implied snapshot store with as-of lookups (no look-ahead tests).

## Macro analysis
Fed rule family and policy gap; FF-futures implied path; hawk/dove lexicon with statement diff and role weighting; SEP dots summary; net liquidity impulse, funding stress, stance, carry-unwind flag; consumer health; surprise z; Sahm; Estrella-Mishkin; curve classification; inflation regime; regime constructor.

## Research (29 sources)
Registry complete (29 ids; categories A10/B7/C9/D3; 4 sub-sources of #29), parsers (RSS/Atom, Crossref, HTML), mechanism library (22), stages 1-4 with confirmation/contradiction/novelty alerts, breadth-normalized asset signal, asset report schema with zero-hallucination citation validator, weekly self-audit. Research feeds into the engine as the `research_signal` driver.

## Financial history and knowledge base
10 episodes with stylized fragility features and verified facts (LTCM: Russia moratorium 17 Aug 1998, $3.65B recapitalization, capital ~$3.6B, 28:1 leverage end-1995, crisis peak 23 Sep 1998; GFC: Lehman 15 Sep 2008, AIG $85B, Bear $2->$10/share, Reserve Primary 97c, $700B request). Stage classifier, fragility index, analogs. FTS5 KB over the four books (local only), retrieval with chapter/page refs, paraphrase guard.

## UX and delivery
Mobile-first client (see `screenshots/`), ticker search with honest resolution, Research tab, coverage requests, Codespaces auto-start (port 8000 opens in <1 s with a warming page; app ready ~10 s; supervised restart), `.devcontainer` with `postStartCommand` + `postAttachCommand`, `.vscode/tasks.json` folderOpen task.

## Not pushed / lost (see 09)
Source-analysis T1-T11 modules, macro map module. Not part of this repo state.
