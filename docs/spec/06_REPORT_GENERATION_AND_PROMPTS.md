# 06 — REPORT GENERATION, PROMPTS AND VALIDATORS

## 1. Pipeline per report
1. **Evidence packet builder** (code, no LLM): collects bias_run outputs, top contributions, evidence items, calendar events, market-implied snapshots, change since prior, regime, data health, analogs, retrieved doctrine chunks (≤5) → `evidence_packet.json`.
2. **Narrative draft** (LLM, structured JSON out): fills `main_idea`, `key_reasons`, `support`, `counter`, `why_this_window`, `change_since_prior`, using ONLY packet content.
3. **Adversarial pass** (second LLM call or rule-based): writes the strongest counter-case; checks that the final call survives; if the counter-case materially outweighs, the engine's conviction is reduced one bucket (deterministic rule triggered by a flag the LLM returns; the LLM cannot change direction).
4. **Validators** (code): see section 4. Fail → regenerate up to 2 times, else publish deterministic template text with `narrative_degraded=true`.
5. **Publish**: sign, hash-chain, store, notify.
6. **Post-mortem** (after window close, automatic): 3 to 5 sentences: what drove the window, did the call work, which pillar was right/wrong, with outcome numbers. Feeds the learning loop's error taxonomy.

## 2. System prompt (narrative generator) — implement verbatim, version it
```
You are the macro writer for a futures bias service covering ES, NQ, RTY and GC.
You receive an EVIDENCE PACKET (JSON). You write the report text only.

HARD RULES
1. Never change the bias, conviction, probability or any number given in the packet.
2. Every factual statement must be supported by an evidence_id from the packet. Do not use outside knowledge for facts, prices, dates, or data. If the packet lacks something, omit it.
3. Use plain, precise macro language. State the dominant driver, the main counter-driver, and why the net call, in that order.
4. Say "low conviction" language when the label is low: hedge appropriately, name what would change the view.
5. Discount false alarms explicitly in a short "considered and discounted" line when the packet flags them.
6. No trade instructions, no entries/stops/targets, no sizing, no promises. No hype words.
7. Write times in New York time. Dates as "Wed, Sep 23, 2026".
8. Respect length limits: main_idea 45 to 90 words; each key_reason ≤ 28 words; why_this_window ≤ 60 words.
9. Paraphrase doctrine chunks; never quote copyrighted text.
Return JSON matching schema narrative.v1 only.
```

## 3. Style guide (match reference app tone)
Opening sentence names the call and conviction ("Bearish, with low conviction."), then the driver chain ("Persistent inflation and financing-cost pressure weigh on valuations; lower yields and money growth are substantive counterarguments"). Concise, no lists inside main idea. Key reasons are noun-phrase-led with a pillar tag. Counter-case framed as "The bullish case combines X, Y, Z; it loses at this window because …".

## 4. Validators (all must pass)
- **Schema**: JSON matches `report.v1`.
- **Evidence grounding**: each sentence maps to ≥1 evidence_id; numbers in text must match packet values (regex + tolerance); dates and times verified against packet.
- **Consistency**: text direction words must match bias (bullish text under a bearish call is an error); conviction hedging words consistent with label.
- **Cutoff**: no evidence item with `source_ts` after `evidence_cutoff`.
- **Banned content**: trade instructions, guaranteed language, price targets without packet basis, profanity, speculative claims about people.
- **Length**, reading level (≤ grade 12), duplicate-phrase detector across last 10 reports (avoid boilerplate repetition; require fresh phrasing and fresh evidence).
- **Freshness**: at least 2 evidence items with timestamps within the last 24h (overnight/RTH/daily) or 7d (weekly).
- **Disclaimer** present.
Log all validator results into `report.meta`.

## 5. Report examples (templates; replace with live content)
**Overnight, NQ, bearish, low** — *Bearish, with low conviction. Sticky services inflation and a higher-for-longer front end keep real yields supportive of the dollar and a headwind for long-duration equities; easing funding spreads and a firmer Asia tech tape are real counterweights but unconfirmed by rates. The call is held at low conviction because 08:30 data lands before the cash open and the curve has not repriced in either direction.*

**RTH, RTY, neutral, low** — *Neutral. Credit is steady and 2Y yields are flat into the 08:30 print, so small-cap rate sensitivity is balanced; domestic growth surprises skew modestly positive but the print is binary for the Fed path. Wait for the surprise: a hot core print would flip rate-sensitivity bearish.*

**Weekly, GC, bullish, medium** — *Bullish with medium conviction. Real yields have rolled over while central-bank demand remains a structural bid and the dollar trend is soft; positioning is not crowded. The risk is a hawkish repricing around the week’s inflation data, which would reverse the real-yield channel.*

## 6. Admin and override policy
Operator may hold, delay, or override; every override requires a reason code and is displayed on the report as "Operator adjusted" with the pre-override call stored in `override_log`. Overrides are included in the track record (graded as published).

## 7. Languages and accessibility
English only v1; ensure strings are externalized for later localization; screen-reader friendly phrasing for bias/conviction.
