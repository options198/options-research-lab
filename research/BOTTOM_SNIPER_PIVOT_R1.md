# Astronaut | Macro Pivot Intelligence R1
Research only; execution_authorized=false; canonical decision remains PASS.

## Source and distinction
Reviewed 2026-12-26: https://bottomsnipertrading.com/ (@Errecck, not the unrelated bottomsniper.com indicator), https://www.patreon.com/BottomSniperTrading/posts/interested-in-101956025 and https://www.patreon.com/BottomSniperTrading/posts/my-1-rule-101113402. Public archive explicitly selects winners and measures subsequent extreme price moves, not trade returns. No proprietary BSI code, full trade history or paid archive was accessed.
Case anchors (archive-reported, not independently verified fills):
- MARA 2023-10-04: ADL support reversal, potential inverse H&S, initial 50% retracement target near $13; site reports $7.54 to $34.09 over 147 days and about 5% initial adverse excursion. https://bottomsnipertrading.com/img/x1709619890754076693-MARA.webp
- COIN 2023-10-04: crypto cohort rally thesis; $73.47 to $283.48 over 173 days. https://bottomsnipertrading.com/img/x1709655728623870316-COIN.webp
- BTC 2023-10-03: broad cross-asset bottom thesis; $27,430 to $73,750 over 163 days. https://bottomsnipertrading.com/img/x1709355093408067937-BTC.webp
- AMD 2023-09-27: accumulation and wave-like projection; $98.07 to $227.30 over 163 days. https://bottomsnipertrading.com/img/x1707190573952557115-AMD.webp
- TSLA 2024-06-14: original $200+ objective; site measures subsequent $436.30 high, not an original target. https://bottomsnipertrading.com/img/x1801624270746825081-TSLA.webp
- IREN 2026-10-04: BSI support breakdown and lower low; site reports $41.76 prior session close to $11.07 over 71 days. Sunday publication requires next executable quote. https://bottomsnipertrading.com/img/x2106934977606902120-IREN.webp
- CLSK 2025-03-20: retrospective claim published 2026-07-06; reported $22–25 target, 17% adverse excursion before high. Not a verified original timestamp. https://bottomsnipertrading.com/img/clsk-2025-03.webp

## Hypothesis registry
H1 ADL trend disagreement near a prior price extreme improves reversal forecasts versus price-only. Use Chaikin ADL, handle zero-range bars and test alternative volume measures. Proxy, not BSI reconstruction.
H2 Prior support sweep/reclaim or resistance rejection distinguishes exhausted selling/buying from continuation. Separate anticipatory and confirmation timestamps.
H3 Index, sector and peer breadth confirmation improves directional calibration; control market beta and correlated votes, group simultaneous calls as one market episode.
H4 Historical path analogs (normalized returns, drawdown, duration, volatility and regime) add value beyond simple momentum/reversal. Match only fully observable historical windows, no future labels during matching, include failed analogs.
H5 Fibonacci retracement and objective wave structure add incremental target-location value; compare to ATR and prior swing targets, predefine anchors, never redraw after outcomes.
H6 Preplanned price zones, staged entries and structural invalidation improve net outcomes relative to a single entry. Model gaps, capital usage and slippage. Separate position management from forecast quality.
H7 After a substantial favorable move, failed structure or giveback predicts continuation failure; compare break-even, structural and volatility exits without hindsight.
H8 Reversal opportunities may carry high implied volatility; underlying directional accuracy need not imply option profitability. Compare no trade, underlying, calls/puts and defined-risk spreads with matched historical chain quotes.

## Integration
Prototype in research/macro_pivot_r1.py produces uncalibrated causal price/volume features only. No signal promotion, no broker access, no changes to frozen Chain-R1 or production endpoints.
Next adapters: point-in-time daily/weekly/intraday OHLCV with session close/arrival, corporate actions, index/sector aligned bars, catalysts and rates/vol regime, historical executable option chains and costs. Persist source timestamp, retrieval timestamp, original/edit version, conditional trigger, target, invalidation, horizon, missing fields and forecast revision history. A public archive card is not a trade.
Fit event-time probabilities of target-before-stop and horizon outcomes (5/20/60/120 trading sessions proposed); censor unresolved observations and handle same-bar target/stop ambiguity conservatively or via intraday replay. Split by time with embargo for overlapping outcomes, cluster by market episode, use broad point-in-time universes including delisted names, and reserve the showcased winners for discovery only. Compare to unconditional, RSI/MA and price-only baselines, then add each family and ablate. Score Brier/log loss, calibration, net expectancy after realistic costs, drawdown, false positives and uncertainty. No numerical probability before calibration. No option EV without matched quotes and calibrated scenario distribution. Keep default PASS until independent review and prospective shadow results.
