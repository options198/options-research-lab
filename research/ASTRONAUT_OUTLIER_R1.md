# Astronaut Outlier Research R1 — discovery / shadow only

## Evidence
On 2026-12-26, reviewed 100 recent posts from @smartertrading411 (2026-11-10 through 2026-12-26). The [December 24 top-10 carousel](https://www.instagram.com/p/DhWAtDeqiW5/) is transcribed into the JSON registry, along with eleven selected recent caption claims. These are trader-reported selected wins, not verified fills or a complete sample. Caption publication dates are not substituted for trade dates; unknown side, expiry, quantities and timestamps remain null. The top ten total $8,651,605.05 as transcribed; recomputed premium returns may differ from broker net returns. No trade claim is a training label or an earnings forecast.

Observed top-10 composition: 9 calls / 1 put; 2 same-day trades (SPX and MU, both reported expiry day); 8 held across calendar days. Entry calendar DTE: 0, 2, 3, 4, 4, 8, 8, 10, 11, 0 (order immaterial). This is selected-winner composition, not a distribution of all opportunities, and cannot estimate win probability. Some posted strikes may require historical reference/split reconciliation. No catalyst is inferred from ticker or date alone.

## Research lane
Existing `engine.py` defaults to 2–21 calendar DTE, a 60-minute replay and no overlapping positions. This is a defensible baseline, not an appropriate restriction for all reported outliers. Do not edit the baseline. Add independent experiments with product-specific calendars and immutable selection before outcome.

| Hypothesis | Necessary ex-ante inputs | Comparator | Status |
|---|---|---|---|
| H01 expiry convexity | Standard contract reference, same-time chain, delta/moneyness, IV, gamma, quote and size | Matched same-symbol/side/decision/target shorter vs longer expiry; stratify moneyness, spread and IV | Paired replay mechanics implemented; cohort construction and real data pending |
| H02 multi-session repricing | Point-in-time news, expectations and event timing, sector relative moves, overnight gaps, IV | Matched non-event and event-failure days at fixed 1/2/5-session targets | Planned |
| H03 low premium asymmetry | Same-expiry complete chain; pre-entry ask, delta, liquidity, IV | Sub-$1 ask vs $1+ adjacent candidate at same expiry; report zero bids and total loss | Paired replay mechanics implemented; cohort selection and real data pending |
| H04 expectations gap | Timestamped consensus, public release, surprise, first completed market response | Price-only and unconditional matched event cohorts; event clock and holdout fixed | Planned |
| H05 index downside convexity | Product-specific SPX/NDX sessions, breadth, vol, futures/ETF context | Matched same regime days and longer-expiry contracts; do not assume ETF session rules apply | Planned |
| H06 opening dislocation | Timestamped overnight/premarket gaps, sector breadth, regular-session executable options quote | Fixed first eligible open vs later confirmed entry and matched gap failures | Planned |
| H07 exits | Full timestamped quote path and entry frozen beforehand | Fixed-target exit, partials, trailing and stop conditions simulated with spread, latency and gaps | Planned |

H01/H03 evaluator deliberately only evaluates preconstructed pairs. It does NOT select contracts, detect catalysts, prove causality, or certify sources. Same decision/time and side are necessary but insufficient for causal comparison. Candidate and baseline must be frozen from an exhaustive eligible chain BEFORE outcomes are attached; comparison must use prespecified matching tolerances (moneyness/delta, liquidity, IV) and preserve excluded or missing records. H02/H04/H05/H06 require cross-session cohorts and H07 needs path-aware replay; do not use H01/H03 pair code for those.

## Data acquisition and replay
1. Retrieve authoritative standard contract master/strike adjustment history, historical bid/ask/size and quote timestamps, and source/rights receipts. Obtain product-specific session calendar; no inferred regular-session options fills from premarket stock quotes.
2. Reconstruct entry and exit chronology for cases only when evidence exists. Where exact times unavailable, label time ambiguity instead of picking a favorable point. Reconstruct full eligible chain and matched failure cohorts. Deduplicate overlap across captions and annual recap.
3. Build frozen candidate and comparator receipts for all opportunities, including PASS, before joining outcomes. Group chronological train/dev/holdout by date, stratify events and prevent overlapping-label leakage. Extend holdout boundary by maximum holding horizon; no tuning on the holdout.
4. Use fixed product-specific decision/target timestamps, bid/ask quotes, size, fees and slippage. Zero bid is conservatively marked zero, not treated as a confirmed fill; missing exits remain unresolved. Same-day and multi-day contracts must be evaluated separately.
5. Compare paired net returns, total-loss rate, coverage, drawdowns, returns under adverse costs, tail risk, and chronological calibration; perform block bootstrap by day/week/event and correction for multiple experiment comparisons. Check how concentrated gains are in single outliers. Benchmark against price-only, unconditional and existing canonical engine.
6. Promote nothing from selected trades. After independent, realistic out-of-sample and forward-shadow evidence, submit to existing validation process; execution remains unauthorized.

## Run
```bash
python astronaut_outlier_research.py
python -m unittest discover -s tests -p 'test_astronaut_outlier_research.py' -v
```

17 local focused unit tests passed under Python 3.12.16. Synthetic pairs test mechanics only. No historical options dataset was acquired or replayed; no full repo regression was run locally. No production integration, execution, data purchase or profitability claim. All outputs PASS / research only.
