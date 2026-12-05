# 07 Known Issues, Assumptions and Risks (read before trusting any number)

## Everything is synthetic until real data is connected
- All reports, track records and calibration in this repo come from `synth.py` (seeded). Sign accuracy rising with conviction proves the code recovers a planted edge, **not** that the model works on markets.
- `config/engine.yaml`: `tau`, `s_ref`, horizon weights and betas are **placeholders tuned on the synthetic world** (neutral rate ~45%). Betas are doctrine priors. Do not use for decisions.

## Unverified items
- Every feed URL in `sources.py` (`verified=False`), every series id in `config/series_map.yaml`, Treasury/NY Fed/FRED endpoints in `connectors/sources.py`, and Kalshi/Polymarket endpoints (in the lost T4 module): written from documentation knowledge, **never run live** (sandbox network blocked).
- VIX spike table (lost T2 module) transcribed from a partly cut-off screenshot.
- Holidays/early closes are rule-based (`rule_based_unverified`); no CME notices loaded. Futures roll dates are approximations.
- Episode features in `config/episodes.yaml` are stylized judgments; only items listed under `checked` were verified against the books.

## Data caveats from the first deliverables (see 01)
Deep ITM IVs of 2-3; crossed quotes; SPX parity-implied r/q unusable at short tenor; IWM dividend field missing; SPY underlying ends 2025-12-12; mirrors end 2025-12-15; 6.5% of SPX rows have iv=0.

## Design limits
- Spillover and exposure priors (map module, lost) are analyst priors, not vendor data.
- Single shared SQLite connection per store with a request lock: fine for a demo, not for production concurrency.
- The in-session monitor and event re-runs are not implemented (no intraday data).
- LLM path is untested against a real provider (fake clients only).
- Research ingestion never ran live; mechanism extraction is keyword/rule based and will be noisy on real text. Replace/augment with an LLM extractor that must still map to the mechanism library and pass validators.
- Consensus history cannot be reconstructed for free; surprise features are unbacktestable until snapshots accumulate or a paid history is bought.

## Bugs found and fixed during the build (so they are not reintroduced)
P9 pillar had no horizon weights (new positioning drivers carried zero weight); validators caught "bullish" wording inside a bearish narrative; PIT test once masked a real look-ahead via `or True`; threaded server needed `check_same_thread=False` + lock; symbol regex bug (`\\-` range) caused a 500; pkill pattern killed the assistant's own shell; sandbox reset destroyed unpushed work.

## Security and legal
- Two secrets were pasted in plaintext chat (GitHub PAT, LSE key): revoke/rotate.
- Book texts are copyrighted: keep `knowledge/*.sqlite` out of git (already gitignored); show paraphrase only; the paraphrase guard blocks 8-word verbatim overlaps.
- "Not investment advice" disclaimer is on every report; no entries/stops/targets/sizing anywhere.
- Source licenses (`config/license_manifest.yaml`) are mostly `unverified`; do not redistribute vendor data.

## Risk register
| Risk | Impact | Mitigation |
|---|---|---|
| Unpushed work lost again | High | push after each green run; CI |
| Real data breaks assumptions (schemas, release times) | High | live contract tests, fixtures, schema drift alarms |
| Overfitting on small real history | High | lockbox, walk-forward, deflated tests, strong priors |
| LLM text drift/hallucination | Medium | evidence packet only, validators, template fallback, human sample review |
| Licensing violations | Medium | complete license manifest; display derived analytics only |
| Calendar/roll errors | Medium | official CME notices, override file, staging replay of holiday days |
