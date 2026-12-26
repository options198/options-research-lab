# Astronaut Moomoo historical archive

This desktop feature runs under the existing quote supervisor on the positioning branch. GitHub does not run OpenD. No credentials, broker orders, purchases or private data uploads are part of the collector.

## Start on Windows

Use the existing Astronaut checkout and Python environment. Close any earlier copy of the desk first. Keep OpenD signed in. From the branch directory run the following in Windows PowerShell for a foreground session.

    .\Start-AstronautArchive.ps1

For current-user login startup run the following instead. It registers or updates one interactive scheduled task and starts it immediately. No password is stored. Leave the checkout in place. The Windows user must be logged in and the PC awake with internet and OpenD access.

    .\Start-AstronautArchive.ps1 -AtLogon

Remove future login startup with the command below. Close the running console to stop the current session. Database files are retained.

    .\Start-AstronautArchive.ps1 -RemoveLogon

Regular desk launches also include the collector. Set ASTRONAUT_ARCHIVE=0 to disable it for the regular desk. The archive launcher uses the local desk only. If Windows blocks execution, follow the existing local script policy. Do not disable it.

## Check the evidence

Open http://127.0.0.1:8787 and choose Market Memory. Check selected symbol subscription flags, writer time, print counts, matched prints and coverage minutes. A running writer alone does not prove the feed works. At the next full regular session verify each symbol has data. Quota rejection, partial rights, illiquidity, unrecognized trade types, delayed timestamps and stale books can all reduce eligible flow. Failed subscriptions are retried. The collector requests K_1M for each underlying and TICKER for selected calls and puts, up to 141 additional code/type pairs alongside existing subscriptions. No automatic paid upgrades. Avoid duplicate desktop processes.

Local files under the Windows user's AstronautData folder:

* moomoo-options.sqlite holds received L1 quotes, prints keyed by date, contract and provider sequence, one-minute stock bars, subscription minutes, premium summaries, signal and outcome records and the frozen result. SQLite uses WAL. Keep the data local, monitor disk space and use SQLite backup rather than copying an open database without its WAL. No automatic deletion.
* moomoo-coverage.json records the latest regular session snapshot, subscriptions, errors and per-symbol counts. Dropped and invalid counters reset on reconnect.
* moomoo-first100.json is refreshed about every 30 seconds while connected. It includes the first 100 observed triggers by day, minute and symbol, including invalidations and passes. Completion requires all 100 follow-ups to resolve. Restart restores the frozen report. The archive continues recording.

## Research definition and limitations

The monitored basket is the desktop's nearest eligible call and put pair per underlying, selected from its two-week chain window. Only call ticks drive this separate selected-contract study. It cannot establish institutional identity, open versus close, package intent, a complete OPRA tape or synchronized national best quotes. A trade at the ask is a proxy. Count real-time regular-type prints at exact bid or ask against a previously received two-sided book no older than five seconds. Match strictly before print time. Require valid positive sizes, at most 15% spread and 35 continuous subscription minutes in the same call. Heartbeats over 25 seconds apart reset continuity. Subscription continuity cannot guarantee zero provider packet loss. A stable network and accurate desktop clock matter.

Use the same threshold and stock scoring functions as POSITIONING_P0.md. Assumes a 100-share multiplier, New York timestamps for naive US times and minute-start stock labels. Validate these with the actual feed before drawing conclusions. The original report tests stock returns. See the additional contract report below. Keep the separate full-chain report unchanged. Missing outcomes remain visible and cannot be replaced with later winners. During later sessions a rate-limited request attempts to recover only post-trigger stock bars using existing historical quota. No stock backfill creates option prints. Expired access or missing bars can prevent completion.

Offline verification:

    python -m unittest -b test_astronaut_archive test_astronaut_positioning test_astronaut_desk test_astronaut_chain

See Moomoo documentation for ticker callbacks, subscriptions and historical bars:
https://openapi.moomoo.com/moomoo-api-doc/en/quote/sub.html
https://openapi.moomoo.com/moomoo-api-doc/en/quote/request-history-kline.html

## All-strike inventory and contract replay update

The quote supervisor now runs two distinct collectors. The selected pair still supplies high-frequency prints and L1 books to the trigger study. A separate scanner requests every nonexpired date Moomoo returns for each of the 47 symbols, groups those dates into windows spanning at most 30 calendar days, and requests both sides without strike or liquidity filters. This includes 0DTE and far-dated options. The scanner gives opening pair subscriptions a 160-second head start and shares a chain request limiter with them. It retries failed dates and refreshes inventory approximately hourly after all dates have been attempted.

Each local chain-YYYY-MM-DD.sqlite stores contracts, expiry checks, successive snapshots, sizes, open interest, IV, Greeks, contract sizes and provider/receipt timestamps. The scanner requests up to 400 codes per batch. Partial batches are retried in smaller groups. Expect significant disk use, potentially several GB per session. Monitor free space. There is no automatic deletion. Moomoo can omit listings or limit requests. The inventory count means both sides were returned for each reported date. No independent listing feed verifies completeness. See chain-status.json and Market Memory for returned contracts, retries and two-sided quotes fresh within 15 seconds of the report. A quote received earlier in the day can be stale. Rotating snapshots do not constitute continuous tick coverage.

The separate moomoo-contract-first100.json uses the same first 100 chronological triggers as moomoo-first100.json. The original stock comparison remains intact. The preselected triggering call is fixed before observing outcomes, with one contract per eligible entry. No alternative strike is selected after the fact. Entry uses the first valid book received within five seconds starting at the modeled entry bar open. Exit uses the first such book starting at the close of the stock exit bar, when its high and low are observable. This bar-based simulation assumes timely availability of the underlying signal. Each side must have positive displayed size, a noncrossed unlocked market and provider timestamps no more than five seconds old. No late snapshots, stock returns, midpoints or model prices substitute for fills. An observed ask or bid does not guarantee execution.

For standard contracts the model requires a matching strike and 100-share contract size recorded before entry. P&L in dollars equals 100 times (exit bid minus entry ask), less the fee estimate. The spread cost versus midpoint is disclosed separately and never deducted twice. The estimate uses Moomoo US regular retail stock/ETF options, zero commission, ORF 0.0122, OCC 0.025 and CAT 0.0003 per side, rounded up together per side to a cent. Sell SEC fee is 0.0000206 times proceeds rounded up to a cent, minimum 0.01. TAF assumed zero. Rates can change. Compare with actual confirmations and version a new study before changing fees. No extra slippage, taxes, financing, exercise or assignment modeled.

Invalidations and passes are preserved. Missing terms, absent quotes and unresolved stock outcomes block the full result. No substitution of a later winning setup. Entries from before the metadata capture update may remain unpriceable. The priced subset is diagnostic only. A completed nonempty 100-trigger study freezes under a separate database key. Only the current cohort is shown. This is historical quote-based simulation, never broker order execution.

Sources
* https://openapi.moomoo.com/moomoo-api-doc/en/quote/get-option-expiration-date.html
* https://openapi.moomoo.com/moomoo-api-doc/en/quote/get-option-chain.html
* https://openapi.moomoo.com/moomoo-api-doc/en/quote/get-market-snapshot.html
* https://www.moomoo.com/us/support/topic4_66
