# Astronaut Outlier Intelligence R2 — archive discovery + frozen replay
Date: 2026-12-26. Draft PR 82; research-only, no trade authorization.

## Instagram sweep
Authorized business-discovery pagination exhausted the public @smartertrading411 cursor: 3,280 unique media IDs, Aug 9 2022–Dec 26 2026; profile metadata reported 3,279 (likely count/snapshot difference; do not assume deleted or hidden content). 3,263 caption-bearing posts; 344 carousels, 1,630 images, 1,306 videos. Captions were conservatively screened for a single dollar-prefixed symbol, explicit numeric from/to or buy/sell pair, and trade/result language. 1,035 broad trade-language posts; 671 numeric-move posts (231 explicit option context; 440 unspecified price type). Six ambiguous multi-symbol/multi-pair or prospective cases excluded. Among explicit context: 170 call references, 59 put references, 2 unspecified side. These are mentions, not unique trades; duplicates and promotional recaps may repeat positions. 65 inferred sub-dollar starting prices, only 26 in explicit option context. No win rate or true trade denominator can be inferred. The private derived source ledger contains no caption copies; no bulk raw captions, images, video or raw licensed option data are committed here.

Most frequent numeric-move symbols: SPX 89, MSTR 53, TSLA 47, NVDA 33, COIN 31, AVGO 29, SMCI 28, NDX 25, LLY 25. 176 explicit fast-trade references among those posts. No claim that these are the entire history of trades; all public captions available were screened but image-only trade graphics and video speech were not transcribed in R2. R1 ten manually extracted carousel claims are separate and overlap with some posts. No social claim is a training label.

## Independent historical replay (H01/H03)
The original uploaded sample options_sample_2022H2 (1).zip was located in the user's Library. The sample permits research and publishing aggregate output, not raw redistribution. Script was committed before replay (0b30d4ca8589bb804a9e806f708a4da1327f4228). SHA256 matches existing Chain-R1 record; 127 daily file hashes and totals verified; 4,294,301 raw records; 290,300 valid parsed SPY short-dated records, 55,872 rejected SPY rows. All 4,294,301 quote_time fields empty. Prior archive calendar check relied on XNYS; this run did not independently repeat it. No exact contemporaneous quote availability or fill evidence.

Predefined five-session stock momentum gives same side for candidate and baseline. Frozen signal-day selection; purchase at next session close quote proxy; exit at following session close quote proxy. One pair per alternate session, same underlying/side/target. Matching spread <=12%, signal absolute log moneyness <=.05, between-leg moneyness gap <=.02, standard identity. H01 2–5 vs 7–14 calendar DTE at intended entry. H03 sub-$1 ask at signal vs >=$1 same expiry, 4–14 DTE at entry. Options must expire after target; no same-day test possible. Costs $0.65 per transaction plus 0.01/.05/.10 per-share extra slippage each side. No threshold changes after replay.

At .01 slippage:
- H01 59/59 resolved: +2.2418% vs +0.3388%, paired excess +1.9030 pp; Q3 excess +5.2566 pp, Q4 excess -1.3388 pp. Candidate median -30.6684%, two total-loss marks vs zero for baseline. At .05 slippage paired excess -0.3818 pp; at .10 -2.0333 pp.
- H03 51/59 resolved; four no matches and four unresolved pairs: +7.6972% vs +10.8470%, excess -3.1498 pp. Q3 -2.3043 pp, Q4 -4.1009 pp. At .05 slippage -5.1491 pp; .10 -6.3420 pp. Candidate median -48.6759%; two total-loss marks vs one.
- These are conditional resolved quote proxies, not portfolio returns. Q3/Q4 both previously researched archive periods. No independent holdout, no 2026 event replay, no causal identification or 0DTE test, and no Delta/IV matching. No rule promotion.

## Brain integration
`astronaut_outlier_fingerprint_r2.py` implements original point-in-time descriptive hypotheses: bullish/bearish continuation, gap recovery/fade, positive/negative expectation surprises, downside breadth-volatility regime. These are frozen heuristic definitions, not trader-derived thresholds, trained probabilities, trades, or findings of profitability. Every base fact needs fresh timestamp, verified source attestation, a validated regular session and aligned benchmark; incomplete event inputs do not generate event labels. Index breadth/volatility are optional for index-specific conditions. Contract stage explicitly waits for full verified chain and canonical EV evidence. Existing `ameiva_trader_intelligence_r2.analyze()` has additive opt-in `outlier_snapshots`; legacy callers unchanged. No production gateway currently verified as supplying this new schema.

## Next experiments
- P0: historical timestamped options chain and underlying bars for 2022–26, exact OCC references and corporate actions; full source rights; timestamped catalyst/consensus/release and session data. Sam's unknown contract facts remain unknown. Separate price movements from options premium.
- P0: identify actual events for R1 top-ten dates, especially MU and SPX same-day; construct pre-event controls and failed analogs across 47 symbols. Test index products separately from ETFs and equities. Compare delta, IV, theta and gamma with transaction costs.
- P1: condition short-expiry experiments on verified catalyst surprise and directional regime; perform chronological untouched holdout with event clustering and multiplicity correction. Do not simply retune H01 on Q4.
- P1: test low premium after delta/IV/liquidity matching and full-loss/unresolved denominators. Estimate expectancy with uncertainty, not nominal premium.
- P1: replay opening news, regime changes and dynamic exits using timestamped quote paths; no selecting peak prints.
- P2: freeze forward shadow forecasts, monitor calibration and drawdowns, compare against untouched canonical baseline; preserve PASS and no execution.
- Visual-only archive items need separately authorized review / media transcription and deduplication; no bulk reposting.

32 focused R1/R2 unit tests passed locally, including 15 new R2 tests. Full repository regression not run locally. No production merge or deployment.
