# Catalyst-to-contract R1
Research only. Independent implementation inspired by public catalyst/valuation concepts; no trader's proprietary strategy reproduced. Base: Chain-R1. Companion to draft PR #2, not a merge or modification of earlier models.

## Reproduce
Run `python -m unittest discover -s tests -p test_catalyst_engine.py -v` from the repository root. The fixture is entirely synthetic. No live feeds, learned probabilities, market predictions or backtest results are implied.

## Inputs and outputs
Supply an issuer-specific public event, underlying snapshot, explicit weighted valuation/convergence/IV scenarios, and timestamped standard option quotes. Each record carries provenance and capture timestamps; quote freshness and IV validity are checked. Caller-supplied rights and verification flags are assertions, not independently established by this module. Forward EPS and assumed multiples are scenario inputs, not provider estimates. The engine reprices calls/puts using a European carry approximation anchored to current midpoint, conservatively enters at ask plus costs and estimates exit at modeled mark less half spread and costs. It ranks scenario return, reports downside and stressed expected P&L, and always outputs PASS for deployment. Scenario weights are assumptions, not calibrated probabilities. Risk filters and price-discrepancy tolerances are provisional. Full premium loss is possible beyond modeled scenarios.

## Next acceptance criteria
1. Collect point-in-time public issuer announcements and historical consensus vintages with lawful access; persist source hashes, arrival time, event taxonomy, surprise and peer exposure. Build independent event ledger with rejected events and unavailable quotes.
2. Fit horizon-specific price/IV distributions from matured events only; compare price-only vs catalyst vs catalyst+valuation against matched baselines. Use clustered uncertainty, time splits, multiple-testing controls and truly unseen data. Freeze parameters before testing.
3. Add American-style pricing with dividends, volatility surface and bid/ask execution models; stress fixed decisions and capital-normalized portfolio returns. Validate calibration and tail coverage.
4. Connect journal and forward shadow feed only after timestamp integrity and independent review. No live authorization or commercial redistribution.
