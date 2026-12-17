# Ameiva Strategy Lab R4

Start the extracted Windows build using START_AMEIVA.bat as described in the README. Check for build identifier `strategy-lab-r4` at /healthz on the opened port. Open **Strategy Lab**. The calculator and report search run locally. The research worker needs new evidence to register cases. No order submission or paid model is required.

## Practice with a hypothetical contract

Use a $100 stock, $100 call, $2 premium, two contracts, $103 target, 48 calendar hours remaining, 40% IV, 10 percentage points of IV stress, $0.06 spread and 4% annual rate. Predict the expiry result before calculating. At expiry $103 yields $198.70 net after entry fees. A flat $100 loses $401.30. Try a $97 target with the equivalent put. Revisit after one day and one week and explain why a correct direction can still lose money.

The manual grid uses a European approximation with an intrinsic floor, zero dividends and a standard 100 multiplier. It deducts half the assumed spread and $0.02 per share on an early sale plus $0.65 per contract per side. Expiry uses intrinsic value and entry fees only. Hours include closed markets. The last profitable sample is conditional on reaching the target at that instant. It cannot predict a fill, a price path, early exercise or a probability of profit.

## Evidence and decisions

* Look up prior CSV reports by ticker, side, strike, expiry and a timezone-aware cutoff such as 2026-12-16T14:25:25-06:00. A retrieval strictly before the cutoff documents an observation only. It cannot prove a recommendation, an exchange timestamp or an executable price.
* The canonical packet separately estimates the premium that gives zero net expected value by adding expected one-contract net dollars divided by 100 to the ask. Modeled exit distributions and execution assumptions stay fixed. Compare the stressed ceiling too. Model error can exceed the entire apparent advantage.
* Technical checks compare later completed bars against the original range, VWAP, momentum and relative strength. These are directional diagnostics. A countertrend thesis may deliberately oppose them. They do not trigger exits.
* For the prospective comparison supply the existing ameiva_evidence_bundle.json workflow with licensed, timestamped inputs. Include expectations, event, outlook and priced-in evidence, historical analogs, fresh verified contract quotes and prior-session variance history targeting the decision session. Recomputed variance is labeled separately. Cached, historical and synthetic packets cannot serve as new prospective opportunities.
* Optional chart_snapshot requires symbol, source_id, fingerprint, rights_cleared, captured_at and completed bars in the noesis_chart_intelligence format. Missing charts make chart rules abstain and prevent their selection as adaptive leaders for that cohort.
* Use the local quote ledger or ameiva_validation_observations.json, an array with contract_id, feed (opra), quote_at, captured_at, source_id, fingerprint, bid, ask, bid_size and ask_size. Use timezone-aware timestamps. The first eligible regular-session quote within five seconds at or after the target must be captured within five seconds. Missing or conflicting first prices leave the comparison unresolved. A target at the close may have no eligible quote. Feed labels and checksums alone cannot authenticate a provider.

## Comparing strategies

The SQLite journal ameiva_policies_v1.sqlite3 freezes choices per symbol, decision time and horizon before scoring. Keep it with the research data. Checksums detect corruption, without external tamper protection. Compare cash, nearest strike, trend, fade, earnings and guidance agreement, guidance divergence, confirmed breakout, volume-confirmed breakout, stressed model ranking and the adaptive selector. These are original test rules. No trader affiliation, proprietary signal replication or independent performance validation is implied.

Each active rule models one contract with a $500 stressed entry cap. Abstentions including unavailable sides contribute zero. Check active counts. Results use the entry ask and later bid, $0.65 each side and $0.02 slippage per share each side, stressed to $0.10. Only complete paired cases enter averages. Unresolved observations can bias those averages. Overlapping cases are correlated.

The adaptive rule considers the same horizon with targets over 24 hours older, 20 distinct decision dates, all prior results available before the decision, at least 10 active choices per eligible rule and positive stressed mean after dropping the best case. Otherwise it stays in cash. These are experimental thresholds. Test against cash and nearest strike on a separate untouched period before drawing conclusions. No actual fills or guaranteed advantage.

Public context includes [BladeMap](https://blademap.ai/), [Jane Street client services](https://www.janestreet.com/what-we-do/client-offering/) and [OIC long call mechanics](https://www.optionseducation.org/strategies/all-strategies/long-call). The system does not import their signals or trader posts.

Run `python -m unittest discover -s tests` and `python scripts/check_ameiva_ui.py` with repository dependencies installed.
