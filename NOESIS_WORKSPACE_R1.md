# NOESIS Founder Workspace R1
Private read-only research integration; not a commercial release or trading system.

## Start
Download/extract this branch from private GitHub, keep existing scanner and contract desk running, then double-click START_NOESIS_WORKSPACE.bat. The new workspace listens only on 127.0.0.1:8766, leaving the original 8765 terminal intact. Python launcher required; existing research-engine dependencies must be installed separately to run those engines (see repository requirements). No credentials or brokerage connection are required for the local CSV views.

Inputs default to USERPROFILE: noesis_latest_scan.csv, latest noesis_contracts_*.csv, optional noesis_evidence_bundle.json and noesis_sec_*.json. The gateway never writes the paper-trading ledger or modifies the scanner. Data views refresh every 30 seconds in the browser. A bar timestamp is not exchange delivery proof, and all local options-chain quotes stay unverified regardless of their claimed timestamp. No paper fills authorized.

## Canonical research wiring
The optional JSON bundle has query and history matching event_forecast.event/outcome, with XNYS_REGULAR_TRADING_MINUTES_V1 horizon basis, and optional variance_panel matching volatility_intelligence.forecast_variance. market and contracts must match empirical_contract.research_rank; valuation_event, valuation_market, scenarios and valuation_contracts match catalyst_integration.research_run. Query decision must be current and minute-aligned. Gateway dispatches canonical functions; those functions enforce provenance, minimum history, chronological labels, contract identity and model gates. An input claiming verification is not an independent data audit. Engine return statuses and reasons remain visible. Foresight 60/390/780 trading-minute horizons are not necessarily end of current/next session. Empirical rank is 60 trading minutes, American approximation, 5-second quote age, 3-second skew. No rank from stale/missing observations. No automatic model promotion.

## Official filing context
Set SEC_USER_AGENT locally to your organization's name and contact email in accordance with SEC guidance. Run python noesis_workspace.py --capture-sec CIK (one request, e.g. NVDA CIK 1045810). Captures are exclusive files; the UI checks envelope digest and filters recent accepted filings. Acceptance is not market dissemination; recent submissions are incomplete. No extraction of actual earnings surprises, live headline aggregator, licensed consensus or automated news polling in R1. No API purchase.

## Commercial release gates
Founder-only first. Before hosted beta: authenticated per-tenant backend, entitlement and data redistribution review, secure secrets, server-side rate limits, audited immutable decisions, monitoring and durable storage. Before paid release: independent historical and prospective validation after costs, risk disclosures, qualified legal/compliance review, reliable support and billing tests. No claims of proven profitability. No deployment or customer data in this branch.

## Tests
python -m unittest discover -s tests -v
Tests include synthetic gate and dispatch checks; mocked dispatch is not real-feed integration. Actual Windows execution, browser review, licensed feed and real-data tests outstanding.

## Historical market context extension
The Windows launcher now opts into a private Yahoo context worker, with at least 15 minutes between completed cycles, for 22 priority symbols. It requires the existing yfinance and timezone data packages. Daily adjusted observations exclude the current NY date; metrics include 5/20/60/252 observation returns, benchmark-relative returns on identical dates, 20-return annualized close-to-close volatility, 60-observation gap statistics, and matched-date beta/correlation. These are descriptive, not complete exchange-session series or point-in-time training data. Headline metadata is normalized and deduplicated per symbol; unknown/future timestamps are excluded. This does not verify headlines, reconstruct consensus, or interpret catalysts. Local JSON snapshots are append-only by unique filename; stale context is labeled. No unverified Yahoo context is passed into canonical empirical forecasts, volatility training, or executable decisions. Check vendor usage rights before any nonpersonal use, data redistribution, or hosted access. SEC capture remains separately opt-in. No paid service or brokerage is accessed. 
