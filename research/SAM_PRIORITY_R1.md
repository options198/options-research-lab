# Priority research: Sam Parikh / SmarterTrading411 — R1
Date: 2026-12-13. Hypothesis research only; no copied signals, no validated performance, no live authorization.

## Source audit
- https://x.com/smartertrader : exact profile inaccessible to browser. Limited indexed excerpts are secondary evidence, not a full timeline.
- https://smartertrading411.com/about-us/ : self-described adaptive momentum approach with hours-to-days holding.
- https://smartertrading411.com/membership-account/membership-checkout/?level=3 : morning preparation includes news, price points, fair value. Exact private methodology unavailable.
- https://www.youtube.com/watch?v=4R40UJb5-Jk : tastylive interview published 2026-06-16; accessible description mentions premium, directional conviction, market structure, GEX. Full transcript unavailable. Do not infer a specific gamma or premium threshold.
- https://www.youtube.com/watch?v=k_zC_jM9yzk : educational video; metadata only.
- https://www.teapaw.org/smartertrader/media : indexed Dec 3 CRWD 250 strike premium claim 2.2->18, 240 strike 2.4->27; Dec 4 recap mentions STX, CRWD, BE, MU. No verified expirations, side, fills, dates of original signals or sizes; not replay labels.
- https://www.nitter.cf/smartertrader/status/2130433430085423546 : indexed Dec 8 lesson on rolling winners; no complete instructions.
- https://www.reddit.com/r/options/comments/1remek0/smart_trader_411_review/ : anecdotal contrary subscriber experience; not audited performance.
- https://x.com/en/tos and https://legal.x.com/data-terms/us/mla.html : no unapproved bulk collection, paid content copying or AI training on X content. Independent market-data research only.

## Independent experiments (not Sam's exact rules)
H1: fundamental revision before price adjustment. Use prior and updated point-in-time forward EPS estimates, assumed valuation multiple fixed in advance, and observed stock price. Compare signed remaining repricing gap versus price-only momentum, with and without sector return residuals. Test scenario multiples independently; no target from future earnings.
H2: news surprise and delayed reaction. Capture official SEC/issuer releases and licensed consensus at arrival; event novelty, magnitude, peer exposure, price reaction at 5/30/60 minutes. Compare matched event vs technical-only baseline. Rumors separate, no MNPI.
H3: premium efficiency. Compare contracts with identical thesis but varying expiry, premium, delta, spread, theta, skew, IV shock; rank by calibrated net expected dollars per dollar at risk; use bid/ask, not peak prints. Existing chain engine remains comparator. Do not replace Greeks with nominal premium.
H4: gamma context. Compare directional continuation under alternative explicitly stated dealer-position assumptions, prior-known open interest and current spot. GEX is a proxy, not known dealer positions.
H5: holding and monetizing convexity. Freeze entry, compare fixed holding horizon (1h, close, next session, two sessions), staged exit, trailing invalidation and rolling to farther strike with all costs and residual exposure. Never guarantee lock-in.
H6: semiconductor supply-chain read-through. Point-in-time memory pricing, guidance, capex and customer dependencies; compare MU, STX, WDC, NVDA, AMD, SMH, QQQ. Model distinct NAND/DRAM/HBM channels, not interchangeable exposures.

## Gate
Prioritize H1-H3 with timestamped independent data. Freeze feature definitions and evaluation splits before new data. Cluster by event/day, account for all failed and unresolved cases, multiplicity, spreads and fees. Compare v0.4/v0.5/Chain-R1 on matched opportunities. Current six-month daily SPY data cannot validate intraday news, historical consensus revisions, or real fills. No strategy promotion. This branch is a research spec and elementary feature prototype only.
