# Adaptive Research Cycle — 2026-12-26

Status: research-only. No orders, execution, deployment, or live recommendation rule.

## Scope and source limits

Public web-indexed profile/post pages and public market-data documentation only. No private posts, private communities, proprietary order flow, confidential algorithms, or authenticated account data were used. Search-index pages often exposed a relative age or crawl date rather than the original post timestamp; those cases are explicitly marked **missing**.

## New public trader observations

| Account | Public source | Post timestamp | Symbol / direction / contract | Entry / target / invalidation / exit | Regime | Classification |
|---|---|---|---|---|---|---|
| @jtsla4 | https://www6.twstalker.com/jtsla4 | Missing; page crawl ~3 months ago | MU; directional stock read, no option contract | Entry: wait for institutions buying dip, then key-level reaction. Exact level/exit missing. | Dip / uncertain institutional participation | Trader claim |
| @shentrades | https://www.nitter.cf/shentrades | Missing; page crawl 5 days ago | SPY 0DTE; calls when RSI <30, puts when RSI >70; 1 strike OTM | Bracket/OCO, stated 1:1 RR, 15% TP/SL; $0.50 move objective. Exact timestamps and fills missing. | Intraday 1-minute, psych levels | Trader claim; not validated |
| @ProblemSniper | https://ww.twstalker.com/ProblemSniper | Missing; page crawl ~3 months ago | META 660C after 650 break; 675 target | Entry trigger and target public; expiration, fill, invalidation, exit, and outcome missing. | Breakout / lotto framing | Trader claim |
| @OptionsPro101 | https://www6.twstalker.com/OptionsPro101 | Missing; page crawl ~3 months ago | Reported wins: INTC 100C, BE 280C, CRWV 102C, AAOI 110C, USO 150C, IBM/AAPL/DELL calls | Reported percentage gains; entries, exits, timestamps, costs, and losing sample missing. | Short week / high volatility, as described | Trader claim; strong selection-bias risk |
| @enrichtrades | https://www.nitter.cf/enrichtrades | Missing; page crawl today | Swing calls; seeks relative strength, higher-timeframe trend, continuation, reasonable option price, liquidity and tight spreads; example HOOD 12/31 calls | Exact fill, target, stop and exit missing. | Multi-day continuation | Methodology claim |
| @RockyTSTH | https://mobile.twstalker.com/RockyTSTH | Missing; page crawl ~3 months ago | MRNA 170C flow alert; INTC call-flow and META gamma-watch examples | Public flow metrics shown, but no independent trade entry/exit or causal attribution. | Options-flow / gamma context | Market-observation claim |
| @Remzztrades | https://mobile.twstalker.com/Remzztrades | Missing; page crawl ~3 months ago | COIN/MU options-spread examples; LITE calls exit reported at $40 from $4 | Account describes selective momentum and spreads; exact post timestamps and complete losing set missing. | Momentum / selective setups | Trader claim |
| @capricekayem | https://ww.twstalker.com/capricekayem | Missing; page crawl ~3 months ago | TSLA 360C; MSFT 517.5C, with stated “out under 517” | Contract and one invalidation are public; entry/exit timestamps and realized result missing. | Short-dated directional | Trader claim |
| @MambaCalls | https://twstalker.com/MambaCalls | Missing; page crawl ~4 months ago | SPY calls/puts and market-structure commentary | No complete contract packet or outcome ledger extracted. | Intraday index options | Claim only; insufficient |
| @Adamoption | https://ngntipkolamrenang.twstalker.com/Adamoption and https://threadreaderapp.com/user/Adamoption | “Nov 18” / “Nov 16” thread labels; year not shown in snippet | System filters 10 names for bullish 2–5 DTE calls; first-hour routine 9:30–11:00 ET; 1–2 trades or none | No complete contemporaneous fills, stops, costs or losing sample. | Opening-hour momentum | Methodology claim |
| @BenBSP | https://wew.twstalker.com/BenBSP | Missing; page crawl ~3 months ago | SMH 9 Sep 570P; added $1.13, average $1.24, scale target $1.75 | Entry and scale target public; stop, exit, timestamp and result missing. | Directional swing | Trader claim |
| @smartertrader | https://www.nitter.cf/smartertrader | Missing; page crawl today | Public watch levels/examples include MU, CRWD, NET, PANW, MSTR, AMD; snippet does not expose a complete trade packet | Entry/target/invalid/exit and results not complete in accessible snippet. | Watchlist / catalyst-sensitive | Observation only |
| @MentoviaX | https://www.patreon.com/MentoviaX/about | N/A (about page) | No specific trade extracted | States biased views on news, sentiment shifts, technical patterns and business trends; no contract packet. | Multi-horizon | Methodology description |
| @korinek_trades | https://twstalker.com/korinek_trades | Missing; page crawl ~2 months ago | SPY/QQQ and VIX reset/rally observations; no complete contract packet | Public page includes claimed recaps and probabilities language, but no full chronological ledger. | Volatility reset / index momentum | Trader claim |
| @GAndersonTrades | https://twstalker.com/GAndersonTrades | Missing; page crawl ~3 months ago | ICT swing/day-trading framework; no complete option contract extracted | No complete entry/exit/cost packet. | ICT / swing-day | Methodology description |
| @kpak82 | https://ww.twstalker.com/kpak82 | Missing; page crawl ~3 months ago | QQQ bull-trap observation around moving averages; no contract packet | Missing exact timestamp, entry, invalidation, exit and outcome. | Trend / resistance | Trader claim |
| @The_RockTrading | https://mobile.twstalker.com/The_RockTrading | Missing; page crawl ~3 months ago | NVDA and macro/CPI commentary; no complete contract packet | Missing. | Macro / technicals / options | Methodology description |
| @oexcapital101 | Public leaderboard reference: https://nitter.cf/tradergrader | 2026-12-21 shown on indexed page | SPY/SPX/QQQ leaderboard result claim (+343%, 2 trades) | This is a third-party leaderboard summary, not an independent fill record; exact contracts, costs, exits and full sample missing. | Selection / public-record ranking | Unverified third-party claim |

## Institutional mechanisms with public documentation

1. **Volatility-surface/theoretical pricing:** Cboe documents model inputs, IV, Greeks, volatility surfaces, delta hedging, dispersion/skew research and risk stress testing. Source: https://www.cboe.com/solutions/options-analytics/theoretical-option-pricer and https://cdn.cboe.com/resources/indices/documents/Cboe_Hanweck_Options-Analytics_Content-Overview-v1.4.pdf

2. **Dealer hedging and gamma regime:** BIS describes dynamic hedging by dealers and how hedging direction can dampen or amplify underlying moves depending on exposure. Source: https://www.bis.org/publications/qr-202403/markets-count-smooth-landing. OIC publicly defines gamma-flip terminology: https://www.optionseducation.org/news?search=&type=Options+FAQ. This supports a feature/hypothesis, not a direct trading rule.

3. **Liquidity and executable marks:** Cboe defines NBBO, bid/ask, and provides quote intervals with quote sizes, OHLC, volume and open interest. Sources: https://res-certification.cboe.com/resources/indices/governance/Cboe_Index_Policies_Practices.pdf and https://datashop.cboe.com/option-quote-intervals. Midpoint or last trade must not be treated as executable entry/exit without quote-side data.

4. **Cost-aware evaluation:** Cboe publishes a transaction-cost methodology for an index strategy and explicitly notes realized costs can differ. Source: https://res-certification.cboe.com/api/global/us_indices/governance/Cboe_Validus_S%26P_500_Dynamic_Call%20BuyWrite_Index_Methodology.pdf#page=9. This supports modeling half-spread/slippage/fees as ranges, not pretending a single fill.

5. **0DTE base-rate warning:** BIS reports very high leverage and strongly negative average annualized returns for 0DTE exposure in its cited sample, with rare extreme winners. Source: https://www.bis.org/publications/qr-202403/markets-count-smooth-landing. This is a population-level caution, not a prediction for any one setup.

## Adaptive experiment selected

**Hypothesis H-AL-2026-12-26:** A public trader's apparent contract edge is more likely to survive if the signal is defined as a two-stage decision: (a) underlying directional/volatility state, then (b) contract filter requiring executable NBBO liquidity, reasonable spread, and expiry/strike sensitivity. A raw “calls/puts from an indicator or flow headline” baseline should be tested against the same directional signal with contract selection randomized within delta/expiry buckets.

- Required features: timestamped underlying bid/ask; option NBBO bid/ask/size; IV/Greeks; DTE; delta bucket; volume/open interest; catalyst calendar; realized move; entry/exit side; commissions/fees/slippage; market regime labels.
- Baselines: underlying direction only; same direction with ATM contract; same direction with delta-matched random contract; proposed liquidity/term/IV filter.
- Test design: chronological train/test; purged/embargoed windows when labels overlap; no use of post-entry max ROI for selection; report expectancy net of spread and fees, hit rate, Brier/log loss where probabilistic, drawdown, and calibration by regime.
- Status: **blocked / not tested this cycle**. Public pages did not provide a sufficiently complete, timestamped quote-and-fill panel. No performance result is claimed.
- Failure conditions: wide spread, stale quote, low size, IV crush, underlying move correct but contract loses, and post-selection reporting bias.
- Confidence: low for any trader-specific edge; medium that quote-side contract filtering is a necessary research control, based on public exchange documentation.

## What changed

- Added a structured public-evidence packet for all 18 registry handles, including missing fields rather than filling them by inference.
- Consolidated the adaptive test around contract-selection and executable-cost attribution, which is distinct from prior packet-freshness/governance work.
- No theorem promoted; production decision remains PASS / research-only.

## Next experiment

Acquire a lawful historical panel with synchronized underlying and option NBBO quotes, then run the four-baseline comparison by regime. First acceptance gate: the proposed contract filter must improve net expectancy and calibration out of sample versus both the ATM and delta-matched random-contract baselines, with the result stable after realistic spread/slippage ranges. Otherwise reject the mechanism.
