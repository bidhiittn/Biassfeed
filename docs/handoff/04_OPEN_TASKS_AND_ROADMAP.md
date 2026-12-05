# 04 Open Tasks and Roadmap (priority order, with acceptance criteria)

Legend: [A] owner's assistant (accounts, keys, decisions, approvals) / [D] developer (code) / [A+D] both.

## P0: Make GitHub the single source of truth again (do first)
1. [A] Revoke the plaintext PAT and LSE key from chat history. Create a new fine-grained PAT for `nq-lang/BiasFeed` with **Contents: write** and **Workflows: write**; store it only in Codespaces/GitHub secrets.
2. [D] Move `docs/ci.yml.example` to `.github/workflows/ci.yml`; confirm CI green (ruff + pytest).
3. [D] Commit this handoff folder; tag `handoff-2026-11-26`. Rule from now on: **push after every green test run** (the reset happened because work was not pushed).
Acceptance: remote main contains this repo + docs; CI badge green.

## P1: Rebuild the lost work (spec + design in 09)
4. [D] Source-analysis T1-T11 modules + tests + report-format changes (est. 1-2 days). Acceptance: 163+ tests, report JSON has `primary_horizon`, `secondary_views`, `catalysts` (1-3, after cutoff), `what_would_change_my_mind`, `already_priced`, `driver_breakdown` (7 buckets), thesis scorecard recorded and graded.
5. [D] Map `macro_core` library + configs + service + API (est. 2-3 days). Acceptance: 19 core tests rebuilt (invariants in 09), `/v1/map/*` endpoints, default-basket flagged, single-asset selection dims the world.
6. [D] Map renderer (themes A/B/C from `reference_images/IMG_1688-1690`; Robinson + Mercator; Path2D bins; glow; pan/pinch/inertia/double-tap; hit-test; filter tables with virtualized list; country panel; notices; scrubber) (est. 4-6 days incl. golden-image checks and 60 fps profiling on a real phone).

## P2: Replace synthetic data with real data (see 08 for keys)
7. [A] Create free keys (FRED, BLS, BEA, EIA, Alpha Vantage) and add as secrets. [A] choose futures vendor (Databento recommended) and consensus vendor; set budget ceilings.
8. [D] Run connectors against live endpoints; fix any URL/schema drift; add recorded fixtures (VCR). Verify every URL in `src/biasfeed/sources.py` (`verified=False` today) and the `series_map.yaml` series ids.
9. [D] Real market-data layer for the four futures (1-minute + daily, roll dates) and vol indices (VIX/VXN/RVX/GVZ) so grading uses real prices; the owner has futures data and can upload it.
10. [D] Start snapshotting consensus and market-implied pricing **now** (irreplaceable history; file 09 of the spec).
11. [D] Real calendar: ingest CME holiday/early-close notices into `config/calendar_overrides.yaml`.
Acceptance: 30 days of live shadow reports with SLO met; data completeness >= 99.5%; vintage tests pass.

## P3: Calibration and governance on real data
12. [D] Re-tune `tau`, `s_ref`, horizon weights, betas walk-forward with lockbox (never-touched last 12 months); log every experiment; deflated tests.
13. [D] Fit conviction->probability on real out-of-sample; re-bucket labels; keep High locked until n>=100 per bucket.
14. [D] Champion/challenger in shadow >= 60 trading days before promotion.

## P4: Production hardening
15. [D] PostgreSQL + TimescaleDB migration (schemas already portable), object store for raw payloads, queue/orchestrator (Prefect/Dagster), auth (passkey/magic link), push notifications (opt-in), observability (OpenTelemetry), backups/restore drill, threat model.
16. [D] C++23/pybind11 kernels for rolling MAD/robust z and analog kNN **only after profiling** shows need; keep Python fallback.
17. [D] In-session monitor (1-minute data) and event-day re-runs at +2/+10 minutes; FOMC 14:00/14:30 checkpoints.
18. [D] LLM provider live (narrative, adversarial pass, post-mortems) with cost ceilings; human review sample of narratives.

## P5: Product completeness
19. [D] Today tab heat map with real data; Research tab with live 29-source ingestion; notifications; offline cache; accessibility audit (AA).
20. [D] Knowledge base: ingest the nine original books + new four locally; doctrine citations in reports (paraphrase only).
21. [A+D] Compliance review: licenses per source (`config/license_manifest.yaml`), disclaimers, no investment advice language.
