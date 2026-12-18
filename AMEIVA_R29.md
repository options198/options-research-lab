# Ameiva R29 | Research desk

## Windows update

This release updates an existing, unmodified Windows R26, R27 or R28 installation. Keep OpenD signed in if already authorized. Ollama is optional. Close the old Ameiva launcher normally with Ctrl+C, extract the Windows package and run Ameiva_R29_Update.cmd with the existing Python 3.13 launcher. Choose the installation you normally use if more than one is listed. No administrator privileges are required.

The updater checks file hashes, creates a dated .ameiva-update-backup in the installation, replaces matching application files and starts START_AMEIVA_PREOPEN.bat. A write failure restores previously replaced files. A custom file stops the update. Personal data and the isolated Python environment stay in place. After the update, the regular preopen launcher starts R29. The preopen launcher uses the existing OpenD research configuration and enables local Ollama. No paid OPRA or hosted language model is enabled by this update.

Check the R29 footer and System view in the window the launcher opens. The local Ameiva_R29_Status.json includes a new pulse check. Watch the last completed bar, worker cycles, and missing counts. A healthy process alone does not establish a current feed. If startup fails, inspect ameiva_terminal.log under the Windows user profile. For manual rollback after a successful update, close the launcher and restore the dated backup files in the installation. Its manifest lists the newly added files with false values.

## Read the evidence

- Research uses Central time. CRWV is the initial ticker. The scanner selects the newest completed minute per symbol across local files. Same-time price disagreements are quarantined. Missing previous closes suppress the day return and opening gap. Stock and reference data must close at the same time. The 1D chart can show separate five-minute evidence with a complete session prefix when the scanner is missing. Chart evidence alone never qualifies a contract.
- Bullish requires price above estimated VWAP, positive five- and fifteen-minute returns and a positive fifteen-minute difference versus the reference. Bearish requires all four negatives. SMH is the chip reference, QQQ the general reference, and SPY the reference for QQQ. Mixed means signs conflict or include zero. Wait means missing or expired inputs. These are descriptive heuristics.
- Compare the event surprise with the relative reaction only if a current, matching prospective packet exists. An attributed headline does not establish an earnings surprise. The application does not recreate a trader's proprietary process. A stock thesis is separate from the cost of an option.
- To study a specific symbol, use Focus during the regular session. It requests the rotating slot on the next connection for up to 20 minutes, retaining SPY. Existing permissions, available contracts and actual push receipts determine coverage. No order is sent. A recent receipt lasts at most 10 seconds. Reconnecting resets eligibility.
- Contracts covers nearby strikes for today or the next trading session with at most 16 subscriptions. It checks subscription, identity, price, expiry, terms, relative spread, neighboring strike consistency when available, and recent stock evidence. Unknown multipliers remain unreported. A standard US stock or ETF from the core universe with exact owner, option code, side, strike, expiration, standard flag and 100-share size can use a clearly labeled 100-share proxy when the multiplier field is absent. No assumption populates verified quote metadata.
- A review also needs at least 18 complete baseline and 10 similar non-overlapping underlying paths. The same-clock five-minute entry is rounded down from the stock minute. Review requires directional agreement, positive baseline and matched means, positive matched median and positive stressed mean after dropping the best result. Stress uses at least $0.10 or the full bid-ask spread in slippage per share. Base cost assumes ask plus $0.02 per share and $1.30 fees per contract. The 2x filter requires at least one matching doubled-cost path. One outlier can satisfy this filter. The table shows full losses too.
- These calculations use regular-close intrinsic value proxies, not historical option executions. They do not predict fills, implied volatility repricing, cash settlement, assignment or profitable exits. The R28 journal measures scenario snapshots and underlying close proxies. It is not a complete record of every R29 review. Long options may lose all premium and costs.
- Local Ollama questions first return Python evidence. The model is optional and may time out. The detailed previous workspace is at /previous. Its original readouts use older presentation rules. The new desk is at / and /desk.

## Weekly practice

Use paper observations. On Monday record the four inputs from memory before reading the badge. On Tuesday alternate a rising stock with a falling peer and explain the benchmark choice. On Wednesday hide the verdict and explain one contradiction in plain language. On Thursday compute a call and put break-even from the displayed costs and compare the stressed outcomes. On Friday revisit Monday's and Wednesday's examples, including passes and missing quotes. Recheck each case after one, three and seven days.

Repeat for 90 days. Weeks 1–3 focus on timestamps and evidence. Weeks 4–6 compare catalysts and price reactions. Weeks 7–9 stress contract costs. Weeks 10–12 evaluate pre-recorded hypotheses on later sessions without changing the rules. Reserve the final days for an audit of missing cases and comparisons to simple benchmarks. This is a practice schedule, not a performance claim.

## Reference material

https://openapi.moomoo.com/moomoo-api-doc/en/quote/get-market-snapshot.html
https://www.theocc.com/clearance-and-settlement/clearing/equity-options-product-specifications
https://www.optionseducation.org/strategies/all-strategies/long-call
https://www.optionseducation.org/strategies/all-strategies/long-put

## Development

Run python -m pytest tests/test_ameiva_r29.py and python scripts/check_ameiva_ui.py. The R29 fixtures are offline. A Windows acceptance run against the user's authorized OpenD, local Ollama and vendor feeds remains required to verify live operation.
