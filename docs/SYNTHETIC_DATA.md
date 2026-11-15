# Synthetic data

`biasfeed.synth.SynthWorld` is a seeded, fully synthetic market/macro world used to exercise the pipeline until real
data is connected. Everything it produces is labeled `synthetic: true` (reports, demo UI banner).

- Drivers: 11 AR(1) macro drivers (z-scores), regimes (quadrant, stock-bond correlation sign, clarity), event calendar
  (CPI, NFP, PCE, ISM, FOMC) with consensus/actual/surprise, vol indices (VIX/VXN/RVX/GVZ analogues), 3% data-outage days,
  false-alarm headlines passed through the triage filter.
- Prices: session segments (overnight, 08:30-09:30 reaction gap, RTH, evening) with Brownian-bridge paths. Returns carry a
  small known dependence on drivers (true betas = doctrine priors perturbed +-20%), so the engine has a modest real edge
  that the evaluation code must recover (and does: sign accuracy rises with conviction; shuffled-label test collapses to 50%).
- Point in time: features at a cutoff only contain data observed at or before it (tested). Persistent drivers are observed
  the prior evening; event shocks at release time.
- Not realistic: no fat tails beyond vol clustering, no intraday microstructure, no real consensus history. Thresholds in
  `config/engine.yaml` (`tau`, `s_ref`) were tuned on this world and are placeholders.

Swap-in path: implement the same read interface on real data (`drivers_for`, `window_prices`, `vol_level`, `events_on`,
`regime_at`, `state[d].headlines`) and the pipeline runs unchanged.

Build the visual reference: `python scripts/build_demo.py` -> `web/demo.html` (self-contained) and `web/demo_data.json`.
Serve live API + client: `python -m biasfeed.serve`.
