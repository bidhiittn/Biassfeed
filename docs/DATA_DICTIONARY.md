# Data dictionary (v1, engine 1.0.0)

Pillars score [-1,+1] (+ = bullish for the instrument). Drivers are z-scores clipped to [-3,3] (robust: median/MAD, point-in-time).

| Driver | Pillar | Meaning of + z | Real source (planned) |
|---|---|---|---|
| policy_hawkish_repricing | P1 | market-implied path moved hawkish | SOFR/FF futures, OIS (own snapshots) |
| real_yield, breakeven, term_premium | P2 | higher | Treasury real curve, FRED T10YIE, NY Fed ACM |
| inflation_surprise | P3 | hotter than consensus | consensus snapshots + BLS/BEA first release |
| growth_surprise | P4 | stronger than consensus | same |
| liquidity | P5 | more liquidity | H.4.1 reserves + RRP - TGA |
| credit_stress | P6 | wider spreads | ICE BofA OAS (FRED), NFCI |
| usd | P7 | stronger dollar | DXY, real-rate differentials |
| revisions | P8 | rising EPS revisions | I/B/E/S-class (paid) |
| geopolitics_systemic | P10 | systemic shock (post triage only) | event feeds + false-alarm filter |

Composite `S = sum(beta[inst][driver](regime) * horizon_weight[pillar] * 2^(-age/half_life) * z/3)`, clipped to [-1,1].
Direction: `S >= tau` bullish, `S <= -tau` bearish. Conviction = `100*clip(|S|/s_ref * agreement * regime_clarity * event_damper * data_quality)`.
Caps: neutral<=Medium; conflicting event<=Medium; degraded data=Low; first 60 reports of a model<=Medium; High locked until
100 graded High-bucket calls; Overnight with 08:30 data<=Medium; operator kill switch locks High.
Grading (pre-registered): see `biasfeed/grading.py` (band = 0.25 x implied move; neutral miss = beyond 1.0 x).
