# Research charter: institutional options intelligence

## Objective
Discover repeatable, net-of-cost opportunities in listed U.S. equity/ETF options; sell research infrastructure only once rights, controls and customer needs are validated. No return promises or acquisition assumptions. First universe SPY, QQQ, TSLA, MU, NVDA, AMD, SMH. Begin with fixed 60-minute long premium; expand only after baseline evidence. 0DTE, short options and live execution excluded from v0.1.

## Evidence-backed research tracks (hypotheses, not established strategies)
1. Relative-strength momentum: test continuation vs reversal conditional on index direction, realized volatility, intraday seasonality, spreads and IV. Baseline unconditional same-delta buy, simple momentum, random matched entry, and no-trade.
2. Event repricing: surprise, novelty, materiality, release/arrival time, pre-event IV and post-event realized movement. Measure stock move and option P&L separately; do not assume correct directional forecast means option profitability. Use earnings event risk work below; avoid leakage from revised release times.
3. Volatility surface: fit no-arbitrage-aware smile/term structure, identify skew, IV vs forward realized volatility, earnings jump premium. Compare European theoretical prices only where appropriate; equity options often American exercise. Never treat risk-neutral probabilities as real-world probabilities.
4. Flow/microstructure: distinguish executions at bid/ask, condition codes, complex trades and open-interest publication lag. Dealer gamma inventory and buyer intent are inferred, not observed. Test whether flow adds incremental predictive power over price and volatility.
5. Regime detection: benchmark/sector direction, breadth, realized vol, rates, macro events. Start simple; compare HMM and tree models only if incremental out-of-sample improvement.

## Source registry
- Alpaca OPRA snapshots: https://docs.alpaca.markets/us/reference/optionchain ; streaming https://docs.alpaca.markets/us/docs/real-time-option-data ; historical https://docs.alpaca.markets/us/docs/historical-option-data . Free indicative feed is not actual OPRA quotes. Use OPRA entitlement for real execution research.
- ThetaData trade/quote pairs https://thetadata.net/docs/operations/option_history_trade_quote.html ; alternative historical data Cboe https://www.cboe.com/solutions/options-analytics/historical-data/ and Massive https://massive.com/docs/rest/options . Compare availability, licensed use and cost; no subscription purchased.
- SEC EDGAR https://www.sec.gov/search-filings/edgar-application-programming-interfaces ; source-time vs arrival-time logging, respectful access and identified User-Agent. Submissions endpoint not equivalent to breaking news wire.
- ALFRED vintage macro https://fred.stlouisfed.org/docs/api/fred/realtime_period.html . Avoid revised macro series leaking hindsight.
- Bryzgalova, Pavlova, Sikorskaya, Retail Trading in Options and the Rise of the Big Three Wholesalers, https://doi.org/10.1111/jofi.13285 . Research illustrates retail cost and profitability problems; avoid cheap-contract bias and gross-only returns.
- Pricing Event Risk: Evidence from Concave Implied Volatility Curves, https://academic.oup.com/rof/article/29/4/963/8079062 . Event exposure can be expensive despite large realized underlying moves.
- Very Noisy Option Prices and Inference Regarding the Volatility Risk Premium, https://doi.org/10.1111/jofi.13365 . Quote microstructure can bias inference; use robust execution assumptions.
- Securities compliance starting point: https://www.sec.gov/about/divisions-offices/division-trading-markets/broker-dealers/staff-bulletin-standards-conduct-broker-dealers-investment-advisers-care-obligations . Seek securities counsel for product classification, advice, execution and marketing; obtain OPRA/vendor commercial rights before redistribution.

## Promotion gates (proposed engineering requirements, not assurances)
G0 ingestion: immutable raw source, event/arrival timestamps, contract identity/deliverable validation, exchange calendar, full quote panel, quality reports, entitlements. G1 replay: preregister hypothesis, costs, universe and horizon; train/validation/untouched chronological holdout, purge overlapping labels, compare baselines and cost stresses. G2 robustness: block-bootstrap by session, multiple-testing correction, calibration against base rates, missingness stress, liquidity and capacity, risk by regime; independently replicate. G3 forward paper: precommit records of every candidate and PASS; track arrival latency, quotes and simulated fills, independently verify outputs. G4 limited live only with explicit authorization, separate capital, kill switches, position/account caps, monitoring and human review; no live execution in this release. Commercial track: counsel, data entitlements, cybersecurity, uptime, customer validation and audit trails; no public launch in this release.

## Build sequence
- Data contract and proof of software behavior (v0.1 delivered).
- Acquire licensed historical quotes/stock bars and calendar; normalize, audit completeness and feature availability. Store raw immutable Parquet plus versioned feature/label datasets.
- Reproduce baselines, test hypotheses, record results and negatives, then evaluate models (regularized logistic, boosted trees, distributional models).
- Add news/event classification with citations and deterministic tool outputs; feed actual received times to replay.
- Flow/volatility and cross-asset models, monitoring, paper research desk; versioned model registry, read-only dashboard and independent review.
- Commercial diligence and validation before paid customers or execution.
