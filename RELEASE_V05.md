# Options Research Lab v0.5 — December 13, 2026

## Results
The v0.5 matched ablation reused the 31 previously inspected SPY signal dates from v0.4 (Sept 30–Dec 27 2022). Both models use the same matured training rows, candidate selection, ridge penalty 10 and minimum 20 training slots; added features are IV, IV minus annualized 20-day realized volatility, log moneyness, years to expiry and relative spread. Matched and frozen v0.4 agree on this sample. The original five underlying features remain unchanged. Both models choose between one near-money call, one near-money put and PASS, not all strikes. The new model's dollar P&L is $1,702.40 vs $1,405.60, with 22 vs 18 trades, lower mean return per trade and higher closed drawdown. Incremental paired block interval includes zero. Not independently validated. Costs stress tested with identical decisions. No live trading authorized.

## Reproduction
Install requirements and run `python -m unittest discover -s tests -v`. To reproduce the ablation using the uploaded vendor archive: `python contract_alpha.py /path/to/options_sample_2022H2.zip --out contract_alpha_report.json`. The data itself is not included. For independently obtained mirror Parquet files install a compatible parquet engine (e.g. pyarrow) and follow `python independent_data.py --help`; actual vendor files were not retrieved, adapter tested on synthetic fixtures only. Source licensing and data correctness pending.

See ACQUISITION.md and SHARED_INFRASTRUCTURE.md. Journal implementation is a tamper-evident append-only prototype, not admin-proof immutable storage. The initial journal records the actual research run, not backdated live predictions. External checkpoint supplied separately; keep it outside the writable database host.
