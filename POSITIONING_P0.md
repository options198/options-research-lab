# P0 positioning research for Astronaut

Historical desk status only. No model promotion, live alerts, trading permissions or institutional identity claims. Uses the scanner's 47 tickers including ETFs. Study v1 asks whether unusually heavy ask-side call activity near the running session high precedes continuation on a retest. No historical sample is bundled.

## Data and budget

Run `python astronaut_positioning_cost.py 2026-12-01` to print both requests offline. The optional --estimate flag uses the Databento SDK and a local DATABENTO_API_KEY for metadata only. Check actual credits, entitlements and historical availability before acquisition. Do not assume free coverage. Never commit credentials or licensed market files.

* https://databento.com/docs/quickstart
* https://databento.com/docs/api-historical/metadata/metadata-get-cost
* https://databento.com/datasets/OPRA.PILLAR

Supply mapped, uncompressed CSV with ISO offset timestamps and decimal prices. Organize full regular sessions under an external folder, one YYYY-MM-DD directory per session. Exclude early closes and holidays. Use one consistent underlying source. XNAS.ITCH bars reflect one venue. For consolidated research substitute consolidated stock bars and track provenance separately.

* ohlcv-1m.csv needs symbol,ts_event,open,high,low,close. Timestamp is minute start.
* tcbbo.csv needs symbol,ts_recv,sequence,publisher_id,bid_px_00,ask_px_00,price,size. Use standard 100-share OCC calls with an unadjusted root. Supply cleaned prints, removing corrections, late, complex and nonregular trades upstream. The parser cannot certify these exclusions or missing feed intervals.

Run `python astronaut_positioning.py PATH_TO_DAYS`. The default report replaces ~/AstronautData/positioning-first100.json. Market Memory reads counts only. Keep earlier reports separately for comparison. Validate session coverage and hashes before interpreting any results. The first 100 are relative to the supplied files. Incomplete feeds or missing early bars can omit signals. No files means no evidence.

## Frozen exploratory rules

At minute close within 30 basis points of the running high, test five minutes of exact ask call premium against the preceding 30 minutes scaled to five. Require positive baseline, at least 3x baseline, 2x bid premium, five ask prints and $100,000. Reject locked, crossed, outside and wider-than-15%-of-ask quotes. The reference level is the ask-premium-weighted stock minute close below signal close. This is an aggressor proxy. Hedging, closing and spreads can confound it.

Keep one trigger per ticker-day in time then symbol order. Preserve misses, invalidations and unresolved paths. Within 15 minutes require a touch and close back above the level. Cancel at 0.3% below level. Enter at next stock bar open inside stop and original high, use opening gap prices, stop first on ambiguous bars, exit by minute 30. Deduct an assumed 10 bps round trip. Bar availability and next-open fills are optimistic. forward_bps is the gross buy-immediately comparison. No contract P&L or profitability conclusion. Compare against matched no-flow events on held-out dates before any promotion.

Run `python -m unittest test_astronaut_positioning test_astronaut_desk`. All unit fixtures are synthetic.
