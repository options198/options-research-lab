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

Use the same threshold and stock scoring functions as POSITIONING_P0.md. Assumes a 100-share multiplier, New York timestamps for naive US times and minute-start stock labels. Validate these with the actual feed before drawing conclusions. This tests stock returns after assumed costs, not option P&L. Keep the separate full-chain report unchanged. Missing outcomes remain visible and cannot be replaced with later winners. During later sessions a rate-limited request attempts to recover only post-trigger stock bars using existing historical quota. No stock backfill creates option prints. Expired access or missing bars can prevent completion.

Offline verification:

    python -m unittest -b test_astronaut_archive test_astronaut_positioning test_astronaut_desk

See Moomoo documentation for ticker callbacks, subscriptions and historical bars:
https://openapi.moomoo.com/moomoo-api-doc/en/quote/sub.html
https://openapi.moomoo.com/moomoo-api-doc/en/quote/request-history-kline.html
