# 01 — PRODUCT SPEC AND UI

Reference: 10 screenshots supplied by the user (Overview, Macro outlooks, Yield b..., NQ bias with Overnight / NY AM / Daily sessions, Brief and Track record tabs, date picker, "Archived overnight session", "Session complete", "NY AM in progress", "Overnight session active", bottom nav Today / Research / NQ). Reproduce the information architecture; dark and light themes both required.

## 1. Navigation
- **Bottom bar (primary)**: assets stacked horizontally: `ES | NQ | RTY | GC`. Optional leading `Today` and `Research`. Active tab highlighted; haptic on switch; remember last horizon per asset.
- **Asset screen header**: asset name, front-month contract label (e.g. NQZ2026; roll handled by data layer), last update time.
- **Horizon selector (segmented, horizontally scrollable)**: `Overnight 6 p.m.–8:30 a.m.` | `RTH 9:30 a.m.–4 p.m.` | `Daily` | `Weekly`. Each pill shows its window under the label. Selected pill filled.
- **Sub-tabs**: `Brief` | `Track record` | `Evidence` (Evidence may be merged into Brief as expandable sections).
- **Date selector**: field showing the report date ("Wed, Sep 23, 2026"), tap opens calendar. Calendar days carry a colored dot (green bullish, red bearish, grey neutral, hollow = no report/holiday). Prev/next arrows. Deep link per date via plain `#YYYY-MM-DD` hash (no query strings).

## 2. Status chips (derive from clock + report state, New York time)
`Upcoming` · `Overnight session active` · `NY AM in progress` · `Session complete` · `Archived · morning session ended` · `Market closed (holiday)` · `Updated in session (v2)`. Show "New York time · hh:mm AM/PM EDT" live clock.

## 3. Report card anatomy (Brief tab) — in this order
1. Kicker: `OVERNIGHT MACRO OUTLOOK` / `NEW YORK AM MACRO OUTLOOK` / `DAILY MACRO OUTLOOK` / `WEEKLY MACRO OUTLOOK`; below it the asset and, where relevant, "NQ & ES".
2. Window line: `Sep 22 at 6:00 PM EDT → Sep 23 at 8:30 AM EDT` and "Ending Wed, Sep 23, 2026".
3. **Bias headline**: large word + arrow (↗ Bullish green, ↘ Bearish red, → Neutral amber/grey). Accessible: icon plus text plus color, never color alone.
4. **Conviction**: `Low conviction` / `Medium` / `High` + small numeric (0 to 100) + calibrated probability ("58% sign-correct, 41 historical reports in this bucket").
5. **The main idea**: 2 to 4 sentences. Must state the dominant driver, the main counter-driver, and why the net call.
6. **Key reasons** (3 to 5 bullets) each tagged with a pillar chip (Policy, Rates, Inflation, Growth, Liquidity, Credit, Dollar, Positioning, Earnings, Geopolitics, Events).
7. **Evidence & risks** (expandable): supporting evidence, opposing evidence ("countercase"), each with source, timestamp, value, and "surprise vs consensus" where applicable.
8. **What changes the view**: explicit invalidation triggers (e.g. "2Y yield +8bp after 8:30 data").
9. **Window calendar**: scheduled events inside the window with time, consensus, prior, importance, and the engine's expected sensitivity.
10. **Why this window**: one paragraph tying the call to the specific session (e.g. why overnight not RTH).
11. **Change since prior report**: what moved the bias, one line per pillar delta.
12. **Meta**: Contract, Confidence, Session (NY time), `Prepared <time>`, `Evidence cutoff <time>`, model version, report version, content hash.
13. **After close**: Outcome strip (Hit / Miss / Flat; realized %, move vs implied move, MFE/MAE) and a link to the post-mortem note (file 06).
14. Footer disclaimer.

## 4. Track record tab
Rolling 30/90/365-day and all-time: hit rate with Wilson 95% CI, count, average signed return per unit of implied move, hit rate by conviction bucket, by horizon, by regime, by event-day vs non-event day, calibration chart (predicted vs realized), equity-curve style "bias-following" curve (clearly labeled hypothetical, no costs), distribution of conviction labels (to show we are not always "High"). List of recent reports with outcome chips; tap to open the archived report. Must include every published report, no filtering of misses.

## 5. Today / Overview (optional but recommended)
Grid of 4 assets x 4 horizons heat map with the latest bias and conviction; "Macro outlooks" cards; yields/curve strip (2Y, 10Y, 2s10s, 10Y real, breakeven, DXY, VIX, MOVE if licensed, HY OAS); next three high-impact events with countdown. Search box ("Search markets & research") over reports and research notes.

## 6. Research tab (phase 2)
Macro dashboards: Fed path (futures-implied), curve, real yields, term premium, inflation (CPI/PCE decomposition, nowcasts), labor, liquidity (reserves, RRP, TGA), credit/financial conditions, dollar. Plus a library of the knowledge-base explainers (file 03) so the user can learn why a driver matters.

## 7. States, edge cases, quality bar
Loading skeletons; offline cached last 30 days; empty state for dates without reports; holiday cards; partial-data banner if a connector failed ("Rates data stale since 08:31, conviction capped"); report versioning chip; time-zone safe (always display New York time plus user local in secondary text); pull-to-refresh; push notification on publish and on material in-session update (opt-in per asset and horizon). Performance: first contentful paint under 2 s on LTE; report fetch under 300 ms from cache. Accessibility AA, dynamic type, VoiceOver/TalkBack labels reading "Bearish, low conviction".

## 8. Visual system
Dark default, light optional, tokens as CSS variables or native theme tokens. Bias colors: bullish green (#2E7D5B-ish / #8FD5B5 on dark), bearish red (#A5373D / #E9B8A9 on dark), neutral amber. Typography: large display weight for the bias word, small-caps letter-spaced kickers. Cards with a 2px top accent colored by bias. No decorative gradients.
