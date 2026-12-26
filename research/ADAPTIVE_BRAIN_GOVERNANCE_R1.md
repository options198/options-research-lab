# Astronaut Adaptive Brain R1 — research and adaptation protocol
Status: proposed research architecture, not a deployed live learner. Execution unauthorized; production remains PASS. Complement existing R46 adaptive research, trader registry, Macro Pivot R1 draft PR #76, intraday watch and data engineering; do not replace canonical modules or frozen baselines.

## Two clocks
Fast runtime clock (design targets only): every fresh market event, assess quality and regime; refresh feature snapshots on completed bars; refresh option estimates from fresh eligible quotes; immediately invalidate stale or contradicted forecasts. Slow research clock: daily source discovery and candidate testing, weekly review and monthly audit. Event-driven runtime requires a licensed live feed, durable workers, and market calendar; scheduled chat research is not the runtime.

## Inputs and regime
Track point-in-time trend, realized and implied volatility/term structure, liquidity/spreads, breadth, cross-asset correlation, sector relative strength, catalyst regime, market session, and options surface. Regime is a distribution over overlapping conditions, not a single forced label. Include UNKNOWN and DATA_FAULT. Track transitions from last stable state; require confirmation or hysteresis for ordinary transitions, but immediate abstention for stale data or hard risk breaches. Distinguish exogenous shock, feature drift and delayed-label performance drift. No observation of future completed bars or revised historical values.

## Specialist routing
Maintain incumbent plus independent challenger predictions by ticker, horizon, regime and timestamp. Candidates include continuation, mean reversion, macro pivots, catalysts/expectations, flow/liquidity, vol relative value and no-trade. Weight by prequential out-of-sample proper loss and uncertainty, subject to shrinkage toward pooled estimates and minimum evidence; account for correlated models and episode-level dependence. Do not infer profitability from classification accuracy. Use frozen distributions for scenario-based option EV, including spread, slippage, fees, liquidity, volatility path, time decay, expiry and portfolio exposure. PASS on missing inputs, out-of-distribution context, unstable calibration or unresolved risk. Never force a trade or change production weights from a raw trader post.

## Drift monitoring candidates
ADWIN (Bifet and Gavalda 2007, DOI 10.1137/1.9781611972771.42), Page-Hinkley and robust rolling distribution diagnostics are candidates, not verified implementations. Calibrate false alarms on temporally dependent series with block resampling and regime replays. Measure detection delay versus false alarms, forecast Brier/log loss and calibration conditional on horizon, net expectancy and downside after costs, missing/late data. Distinguish detection of feature drift from error drift; forecast errors arrive only after their outcome window settles. When drift is suspected, freeze relevant production recommendations, re-estimate in shadow, retain incumbent and roll back if challenger degrades. No uncontrolled self-modifying code.

## Permanent learning ledger
Append-only entries: source URL/license, published/retrieved timestamps, hypothesis ID, observation versus inference, mechanism, counterexamples, regime and horizon, required fields, data hashes, code commit, test ID and split boundaries, trial count, forecast and outcome timestamps, costs, metrics with uncertainty, decision, reviewer and rollback version. Status DISCOVERED -> SPECIFIED -> REPLAYED -> SHADOW -> REVIEWED -> ELIGIBLE; alternate REJECTED, QUARANTINED, BLOCKED, RETIRED. Preserve losers and inconclusive tests. Deduplicate by normalized hypothesis and market episode. Revisit cases 1/7/30/90 days after outcomes where appropriate; re-open when regime changes.

## Evaluation and change control
Pre-register hypothesis, target, horizon, baseline and pass/fail criteria before test. Use chronological walk-forward splits with purge/embargo, grouped overlapping event windows, point-in-time universe including delistings where relevant, untouched final period and prospective shadow. Adjust for multiple trials; track every attempted strategy. Estimate uncertainty by block/episode resampling. Include adverse scenarios and degraded feeds. Compare against no trade and simple price/vol baselines. Distinguish execution simulations from actual fills. Require independent review and separate authorization for production promotion. Record frozen versions, change reasons and rollback. No automatic merge or deployment.

## Research queue / cadence
Daily: discover new ideas (trader observations, public institutional research, exchange specifications, academic literature), select one high-value experiment and identify data blockers; record actual changes, not promises. Weekly: challenger comparison, model failure map, data gaps and proposed promotions/demotions. Monthly: cross-regime stress audit, calibration, false alarm/detection latency review, overfitting audit and archive maintenance. Interleave historical episodes (crash, recovery, range, rate shock, low vol, earnings gaps); predict before revealing outcomes. Separate tasks: trader extraction, data procurement, regime adaptation and intraday context.

## Implementation order
1. Inventory existing regime/forecast/settlement interfaces and current R46 modules. 2. Define immutable event/forecast/outcome schema; connect verified feed and outcome settlement. 3. Build quality gate and shadow drift monitor. 4. Run chronological baseline and synthetic shock/stale data tests. 5. Implement shadow routing and regime-specific calibration; compare to static ensemble. 6. Integrate option EV only after verified historical chain and latency/cost models. 7. Prospective shadow, independent review, rollback rehearsal.
No verified production feed, executed replay, or proof of profitability is implied by this design.

## Research references
- Andrew W. Lo, Adaptive Markets Hypothesis (2024): https://academic.oup.com/book/56096
- Bifet and Gavalda, adaptive windowing (2007): https://epubs.siam.org/doi/10.1137/1.9781611972771.42
- Bailey et al., probability of backtest overfitting: https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2326253
