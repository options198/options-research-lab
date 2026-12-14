# v0.3 — First historical-market research run

Source: HistoricalData.net free sample uploaded by project owner, July 1–December 30, 2022. Raw dataset excluded from this release. Bundled license permits free-sample evaluation subject to redistribution restrictions; seek written clarification before commercial use of sample-derived models or results. The release includes only aggregate statistics, code and synthetic fixtures.

## Reproduction

Python 3.11+ with `pip install -r requirements.txt`. Then:

```
python -m unittest discover -s tests -v
python real_study.py /path/to/options_sample_2022H2.zip --out real_study_report.json
python promotion.py real_study_report.json --out strategy_gates.json
```

The loader verifies the archive's daily-file names, SHA-256, sizes, row counts, date field, duplicate contract/date keys, calendar completeness (exchange_calendars XNYS) and aggregate row count. This is verification against the bundled manifest, not independent authentication or assurance of every quote's correctness. The prior baseline code is preserved unchanged. Only SPY rows with 0–21 DTE are normalized for this experiment; the four strategies select 7–21 DTE on signal day, enter next session and exit one session later, every other signal date. We assume a standard 100-share deliverable (not independently verified). 55,872 of 346,172 short-dated SPY rows are rejected by strict numeric parsing (blank numeric field). 290,300 are accepted. All 240 strategy-outcome slots resolve using quote proxies; outcomes across strategies share dates, so they are not 240 independent observations.

## Actual results and limitations

See `real_study_report.json` for summary statistics by strategy, slippage level and time period; `strategy_gates.json` for fail-closed eligibility. Commission $0.65 per side, base additional slippage $0.01/share per side, stress values $0.05 and $0.10. Entry at ask plus slippage and exit bid minus slippage. Dollar P&L sums one contract per trade, not return on a funded account. Mean return equally weights percentage return on each premium. No trading orders or deployment. Exact quote age is unavailable for every record; archived values may be revised and not demonstrably available at original decision time. A closing quote is not a fill. Bootstrap intervals are descriptive (2,000 circular block resamples, 5 signal slots, conditional on resolved returns), not multiplicity-adjusted inference. Calendar quarters use non-crossing trades; one crossing trade per strategy is included in full-period but omitted from both subperiods. No independent holdout, no intratrade drawdown, and no live forward validation. All strategies blocked.

## Next study protocol (pre-registration template; parameters provisional)

1. Use this sample only for development; do not relabel it as a pristine test set after inspecting it. Acquire independently licensed multi-year EOD and intraday NBBO data with trustworthy time and reference metadata. Verify adjusted deliverables and corporate actions. Start SPY and QQQ, then TSLA separately after validating split handling. Verify rates and event times as-of, not just current published revisions.
2. Construct lagged features: 1/5/20-session returns, 20-day realized volatility, relative strength to benchmark, trailing drawdown, ATM IV level/term structure and skew, bid/ask spread, days-to-expiration, moneyness. All data must be available before signal timestamp. Exclude daily fields that cannot be shown available at that time. Fit scalers and missing-value handling only on training periods.
3. Baseline comparison: frozen simple policies vs logistic regression for probability of positive net return, regularized regression for expected net return, and boosted-tree challengers. Label one fixed contract holding horizon and measure quotes at both sides; retain missing exit outcomes separately and apply explicit conservative sensitivity. Compare calibrated probabilities, expected returns and net dollar and percentage P&L. Build point-in-time news and flow features only when timestamps and rights are verified.
4. Precommit chronological training/validation/test date ranges on the new dataset; use gap/embargo at least as long as the maximum holding period; tune only on training/validation. Freeze selected model, threshold, target, feature version, cost assumptions, and universe before opening final holdout. Compare performance by regime and across symbols; cluster uncertainty by session, control multiple testing, evaluate portfolio exposure and tail risk.
5. Require independent execution research with bid/ask sizes, quote ages, market latency, rejected orders, capital and intratrade risk. Run forward paper-trading with immutable predictions and no broker orders. A research gate is not a trading authorization.

## Intellectual property and governance

Do not embed licensed raw quote files, raw rows, credentials, or trade-level records in distributable packages. Save immutable experiment versions and sources. Review market data and news licensing and securities regulatory obligations with qualified counsel before launching any commercial or automated trading product.
