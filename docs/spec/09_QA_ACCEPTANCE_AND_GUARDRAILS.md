# 09 — QA, ACCEPTANCE CRITERIA, MILESTONES AND GUARDRAILS

## 1. Milestones with acceptance criteria
**M0 Foundations**: repo, CI (lint, type-check, tests), IaC, config system, calendar service with CME holidays. *Accept*: 10 historical calendar tests pass incl. DST; reproducible dev environment in one command.

**M1 Data spine**: connectors for FRED/ALFRED, Treasury yield curve + real yields + auctions, NY Fed (SOFR, EFFR, RRP, SOMA, ACM term premium), BLS, BEA, Atlanta Fed GDPNow, CFTC COT, Fed H.4.1, CBOE vol indices, futures market data (1m bars + daily) for ES/NQ/RTY/GC, event calendar + consensus snapshotter. *Accept*: 99.5% data completeness over 30 days; vintage tests (value as of date X equals documented first release); raw payload archive populated; license manifest complete.

**M2 Feature store**: all file-04 features with specs; point-in-time correctness tests; backfill to ≥ 10 years where vintage data allows. *Accept*: no-lookahead test (shuffle future data, features at t unchanged); feature registry documented.

**M3 Bias engine v1**: pillars, matrix, regime classifier, composite, conviction, caps; golden tests on 20 frozen historical states; property tests; explainability outputs; shadow run over backfill. *Accept*: engine reproducible via inputs_hash; baseline metrics computed; neutral rate in 25–55%; no High conviction before calibration unlocks.

**M4 Reports**: evidence packet, narrative generator, adversarial pass, validators, immutable store, API. *Accept*: 100 consecutive generated reports pass validators or fallback correctly; hash chain verifies; zero numeric mismatches between text and packet.

**M5 Client**: asset tabs, horizon selector, Brief, date archive, status chips, dark/light, offline cache, deep links by hash date, accessibility. *Accept*: Lighthouse PWA ≥ 90 mobile; manual QA on iOS Safari and Android Chrome; screenshots match IA of reference.

**M6 Scheduler and updates**: full daily/weekly rhythm, event capture, in-session monitor, notifications, versioning. *Accept*: 10-day staging replay hits publish SLO; DST/holiday tests; no duplicate publishes; flip-flop hysteresis verified.

**M7 Evaluation**: outcome grader, track record tab, calibration charts, baseline comparisons, methodology page. *Accept*: independent recomputation (notebook) matches stored metrics to 1e-9.

**M8 Learning and hardening**: walk-forward framework, champion/challenger shadow mode, drift monitors, kill switch, runbooks, load/chaos tests, security review. *Accept*: promotion checklist executed on a dummy challenger; restore-from-backup drill; threat model signed off.

## 2. Test plan
- Unit: feature math, normalization, surprise_z, regime logic, conviction caps, grader.
- Property-based: monotonicity (hotter inflation surprise never raises NQ composite in inflation-shock regime), symmetry (mirror inputs flip sign), bounds (scores within [−1,1]).
- Integration: connector contracts with recorded fixtures (VCR); idempotent reruns; failure injection (kill connector, LLM, DB).
- Replay: end-to-end daily replay of 20 historical days incl. FOMC, CPI, NFP, a holiday, a half-day, a gap day.
- Backtest sanity: shuffled-label test (hit rate ≈ 50%), time-reversal test, permutation test of pillars.
- Security: authn/z, secrets scanning, dependency audit, SSRF in connectors, rate limits.
- UX: usability test on small screens; copy review for tone and compliance.

## 3. Guardrails (hard)
1. **No investment advice**: product copy, onboarding, and every report carry a disclaimer: educational/informational macro analysis; not a recommendation; futures involve substantial risk of loss; past performance is not indicative.
2. **No unverifiable claims**; no fabricated sources; no invented consensus.
3. **Licensing**: respect each vendor's terms (storage, display, redistribution). The app displays derived analytics and attributed values per license; never republish raw licensed series if prohibited. Scraping sites that forbid it is out of scope; use APIs or licensed feeds.
4. **Model risk**: High conviction locked until calibration data exists; automatic degradation on drift; operator kill switch.
5. **Data privacy**: minimal PII; no sale of user data.
6. **Transparency**: methodology page, grading rules, model version visible per report.
7. **Accessibility** and clear non-color indicators.
8. **Auditability**: immutable reports, override log, inputs_hash for reproduction.
9. **Market-hours integrity**: never backdate; `prepared_at` is real server time.
10. **Safety on volatile days**: automatic conviction caps and visible event-risk banner.

## 4. Documentation deliverables
Architecture decision records, data dictionary (every feature/pillar with formula and source), runbooks (publish delay, data outage, bad report retraction procedure = new version + note), methodology doc for end users, onboarding doc for new data sources, post-mortem template, quarterly model review template.

## 5. Definition of Done (project)
All milestones accepted; 60 consecutive trading days of live shadow + live publishing with SLO met; calibration dashboard live; every report reproducible; owner sign-off on a full-week dry run (Sunday weekly → Friday weekly grading) with zero manual intervention except planned overrides.

## 6. First-week action list for the assistant
1. Set up repo and CI; 2. implement calendar service; 3. connectors FRED/ALFRED + Treasury + NY Fed; 4. start **snapshotting consensus and market-implied pricing immediately** (irreplaceable); 5. stand up market data for 4 futures; 6. draft the data dictionary; 7. produce a clickable UI prototype with fake data matching file 01; 8. share ADRs for stack choices.
