# Options Research Lab v0.2 — Historical market intelligence

Private research only. No live broker orders, trading permissions, or production authorization. v0.1 retained unchanged as a separate engine; v0.2 adds independent historical baseline paths, not a validated alpha model. Requires Python 3.11+ (hashlib.file_digest); timezone database required. No external packages.

## Reproduce the build

```sh
python -m unittest discover -s tests -v
python historical.py examples/synthetic_eod.csv --source synthetic_eod --calendar examples/synthetic_sessions.txt --out /tmp/eod_demo.json
```

Synthetic fixture uses artificial consecutive dates, not a real exchange calendar. One unit test checks a vendor-published SPY example (September 15, 2022, 390 put expiring September 16: bid 2.55, ask 2.58). Source: https://historicaldata.net/options.html. No real entry/exit pair or real strategy results are available. Bulk downloads from the working environment failed; no licensed files are included.

## First actual experiment (private, SPY only)

1. Download the 239 MB July–December 2022 option sample via https://historicaldata.net/samples.html. Review use terms and verify the vendor's manifest/checksums before processing; do not run vendor scripts without inspecting them. Keep the archive private. Do not redistribute raw data or sell derived results without checking rights.
2. Prepare an independently verified NYSE trading-session list covering the sample: one YYYY-MM-DD per line, sorted, no header. Do not infer the calendar from observed quotes: an absent session must be detectable. Check standard 100-share deliverables via reference records. Initially exclude TSLA because of its 2022 split.
3. Run `python historical.py /path/options_sample_2022H2.zip --source historicaldata_eod --symbol SPY --calendar /path/sessions.txt --out eod_report.json`.
4. Inspect all rejected rows, missing signal days, unresolved entries/exits and zero-bid marks. The pipeline uses daily snapshots (precise availability/quote age unknown); quote proxies are NOT observed fills. Vendor source labels are declarations, not cryptographic proof of provenance. Contract IDs filter nonstandard roots, not all adjusted deliverables. The in-memory reader may require substantial RAM for larger archives.

Four predeclared baselines: always call, always put, 5-session momentum, 5-session reversal. Use the signal day's chain, choose a near-ATM 7–21 DTE liquid contract with target 14 DTE, enter at next session ask plus slippage and exit the following session bid less slippage. Every other eligible signal date, one contract, $0.65 commission per side, $0.01/share extra slippage. Entry spread/size screening at the snapshot is an idealized conditional execution proxy. No rolling forward to the next available quote. Missing outcomes do not vanish: recorded explicitly. No portfolio capital model, realistic latency, or intratrade drawdown. All strategies remain blocked from production.

## Intraday track

Cboe Option Quote Intervals: https://datashop.cboe.com/option-quote-intervals and https://datashop.cboe.com/documents/Option_Quotes_Layout.pdf. Download/unzip 1-minute CSV files, concatenate headers once for multiple sessions, and supply independent exchange calendar. Run `python intraday.py quotes.csv --symbol SPY --calendar sessions.txt --source cboe_interval --out intraday_report.json`. Required fields: underlying_symbol, root, quote_datetime, expiration, strike, option_type, bid, ask, bid_size, ask_size, underlying_bid, underlying_ask. Time zone Eastern; timestamp is interval end. Four baselines: always call, always put, 30-min momentum and reversal. Select at 11:30 ET, simulated entry at 11:31, exit 12:31. Near-ATM 2–21 DTE, target 7 DTE. Assumes snapshots accessible immediately in a hypothetical historical replay; Cboe historical/delayed delivery cannot power live 11:30 decisions. Quote age and fill priority not known. CSV parser follows published schema but no actual vendor file was accessible to test. Independent reference verification and early-close handling required. No IV feature in these baseline comparisons. Existing v0.1 analog engine is not automatically fed these snapshot records, as its freshness requirements differ.

## Procurement order
- HistoricalData.net free EOD 127 sessions: https://historicaldata.net/samples.html
- ORATS free AAPL one-day minute sample: https://orats.com/one-minute-data (separate schema; not implemented yet)
- Cboe 1-minute SPY/QQQ NBBO: https://datashop.cboe.com/option-quote-intervals
- Databento historical OPRA cost estimate and rights: https://databento.com/options
- ThetaData quotes: https://www.thetadata.net/

## Next research gates
First audit actual data and baseline results. Then pre-register a larger time-separated study spanning multiple regimes (2020–2025 where available), with separate development/validation/final holdout dates, cost sensitivity, clustered/session bootstrap uncertainty, baseline comparison, calibration, and data rights review. The initial 2022 sample is an exploratory development set, not a final test set. Add volatility features and news only after validating timestamps. No claim of profitability until independently reviewed out-of-sample results and forward paper execution are available. Never treat synthetic tests as market performance.
