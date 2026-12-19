# R5 — Unified market and stock intelligence (research only)

Stacked on R4 (#34), R3 (#33), R2 (#32). Latest prior branch CI passed. No live trading, paid feeds, or main merge.

## Implemented
- Exact same completed-bar timestamp cohort; duplicates, stale rows and mismatched indices excluded. Contemporaneous SPY/QQQ tape classification, sector-relative momentum deterioration/recovery, within-sector 15-minute ranks. Not a predictive regime model, true overnight gap or authenticated feed.
- Matched year-over-year public financial statement comparisons; revenue, EPS and operating margin changes. No assumed intrinsic valuation.
- Peer reaction around public catalyst; peer relationship must be known before event; aligned benchmark windows. Not causal propagation.
- Canonical noesis_reasoning path now invokes optional stock_intelligence inputs: fundamentals, expectation_discrepancy, peer_reaction and premium_references. R3 components no longer only standalone. Inputs are explicit external evidence, not automatic data ingestion.
- Model disagreement across unconditional, price-only and catalyst empirical up weights. 25pp spread or crossing 50% flags conflict; threshold exploratory, not fitted. Missing models retained. Canonical packet adds a separate cross-model review field; existing provisional filters unchanged; every decision remains PASS.
- Corrects pre-open variance/intraday mismatch: provide variance_decision_at and history for the current target session, no future or unrelated vintage. Existing HAR/GARCH/EWMA/mean/last arms remain intact. Missing vintage blocks that engine. This is not an intraday IV forecast.
- Local tape exposes unified_market and assistant routes breakdown, valuation, market regime and related queries into it, and includes canonical stock evidence if present, marked stale if appropriate.

## Inputs
Use the existing canonical bundle with optional stock_intelligence dictionary. Each optional source follows the respective Python function's schema and chronology; no synthetic default. variance_decision_at is the actual timestamp at which the prior-session variance history was usable, before current regular open. A source metadata declaration is not external authentication. Existing adapters may not yet populate these fields; add verified source-to-schema mapping next.

## Remaining research
1. Acquire licensed historical option quotes and live regular-session observations; verify data rights/coverage, clock and actual quote semantics. Fit expectation and premium residual models from mature inputs.
2. Fit and compare predictive regime and sector propagation models; measure incremental forecasting power against common baseline. Distinguish true opening gap from daily relative strength.
3. Existing first_passage.py classifies target/stop/ambiguous/unresolved on minute paths; no fitted conditional first-passage forecast. Existing ameiva_flow.py provides partial quote-side trade classification, no verified institutional or dealer identity. Neither is evidence of alpha.
4. Integrate calibration/error review from R4 prospective ledger; drift alarms using frozen later cohorts and model selection only after independent validation. Add order-flow data and exit execution comparison; no automated retraining.
5. Validate same opportunity set with all PASS/missing cases, net costs, cluster uncertainty, drawdown and prospectively frozen forecasts. No live or paper fill authorization.

## Research cycle
Day 1 audit capture, Day 2 prerelease thesis/expectations, Day 3 calibration and disagreement, Day 4 structure and momentum, Day 5 same-thesis contract comparison, Day 6 joint risk and blind replay, Day 7 error review; revisit at 1/3/7/14 days. All thresholds proposed, not guarantees.
