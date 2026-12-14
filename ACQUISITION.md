# Independent data acquisition and locked evaluation plan

As of 2026-12-13. No credentials supplied; no purchases or checkout performed. Uploaded HistoricalData.net H2 2022 data remains the development sample. It is not independent. Raw licensed data must remain outside the repository.

| Source | Advertised coverage | Status / action |
| --- | --- | --- |
| [Dubach preservation mirror](https://github.com/anahatsingh-ui/options-dataset-hist) | SPY/IWM 2008–2025; QQQ 2011–2025, year-partitioned Parquet and underlying prices | Mirror claims MIT and research/education use; original archive offline, upstream exchange rights not verified. HTTP/download access failed. Need verify provenance, hashes, exact close, bid/ask, sizes, multiplier, licensing. Adapter implemented, fixture tests only. |
| [OptionsDX SPY](https://www.optionsdx.com/product/spy-option-chains/) | 2010–2023, EOD through minute frequency; $0–$50 product variants | Checkout/account and terms review required; sample URL inaccessible. No order placed. |
| [Databento options](https://databento.com/options) | Historical OPRA since 2013, resolution varies | Advertises $125 new-user historical credits; need account, cost estimate and terms; prefer minute NBBO, not prints only. |
| [Alpaca](https://docs.alpaca.markets/us/docs/historical-option-data) | February 2024 onward | Need credentials, OPRA entitlement; indicative not executable. |
| [ORATS](https://orats.com/one-minute-data) | Minute data since Aug 2020 | Licensed purchase for full history; single-day free sample not multi-year validation. |

## Frozen research policy
- Acquire SPY 2023–2025 daily quotes plus verified unadjusted underlying closes. Independently cross-check randomly selected observations with a licensed second feed; check corporate actions, OCC deliverables, missing sessions, stale/locked/crossed quotes, quote sizes, IV units and timestamps. Record exact data hashes, vendor terms and access dates. No redistribution until legal clearance.
- Before inspecting performance, freeze code/config hash, eligible 7–21 DTE contracts, same v0.4 baseline, $0.65/side and $0.01/share extra slippage, precommitted two-session schedule; no hyperparameter tuning on holdout. Freeze the 10-feature challenger and independent matched comparator. Use 2023–2024 for development and chronological walk-forward analysis; leave 2025 untouched until a separately reviewed protocol and final code freeze. This is proposed, not evidence of holdout results. No use of adjusted spot for moneyness. Reject unsupported adjusted deliverables.
- Report paired net dollars/opportunity, capital-normalized returns, drawdowns, calibration, coverage, uncertainty, fixed-decision cost sensitivity and missing/unresolved trades. Correct for multiple tests. A positive descriptive result does not authorize live trading.
