# Ameiva R25 — next-session continuity and quote reconciliation

## Operation

Run from the extracted R25 folder, with the previous local journals/data root retained. The Windows launcher continues to supervise the workspace. If your OpenD session and existing rights are configured, set these in the PowerShell session that launches Ameiva:

```powershell
$env:AMEIVA_MOOMOO_EXISTING_RIGHTS = "1"
$env:AMEIVA_MOOMOO_AUTO_DISCOVERY = "1"
$env:AMEIVA_MOOMOO_SYMBOLS = "SPY,QQQ"
$env:AMEIVA_OVERNIGHT_SYMBOLS = "SPY,QQQ,NVDA,TSLA,MU,CRWV"
.\START_AMEIVA.bat
```

No paid feed purchase, broker order, new entitlement or model request is made by starting this release. Do not set existing-rights flags unless you have the applicable data access and private recording rights.

## Overnight

Ticker research has a 24H timeframe. It calls Moomoo OpenD historical 5-minute candlesticks with Session.ALL if existing rights are configured. Not all instruments have overnight coverage. If unavailable, extended-hours Yahoo data is separately labeled as pre/post only. Incomplete, conflicting, future or invalid observations are excluded. Moomoo time_key is a vendor bar label in US Eastern time; eligibility is conservatively delayed one bar and is not a verified exchange close. The overnight view uses actual observations, not interpolation. Daily quantitative history remains regular-session-only.

The background next-session watchlist defaults to six symbols (at most eight). It refreshes every five minutes after a completed cycle and uses the exchange calendar to determine the next regular open and last completed close. The change from that close is descriptive, not the next opening gap. Cross-asset context uses separately labeled 5-minute vendor data for equity futures, crude, gold, dollar and regional indices, with strictly time-matched reference bars only. Source availability, market-specific timing and delay are not independently validated.

## Public headline collection

The worker polls seven configured public feeds (BBC World/Business, Federal Reserve releases/speeches, ECB, BOJ, WTO). It records attributed headlines and links only, publisher-reported timestamps when present, first observation separately, feed health and 14-day private retention. The feed coverage is partial; no article, consensus, impact or verification is inferred. News is not automatically inserted into a canonical catalyst evidence bundle. Set AMEIVA_DISABLE_GLOBAL_NEWS=1 to disable collection. Third-party headlines are for private reading; validate licensing before external redistribution or automated downstream use.

The next-session page surfaces the current brief, global market context, source health, public headlines and options bridge. Ask Ameiva can use descriptive overnight and macro context; the hosted model is still optional and its separate API credentials/billing are not configured automatically.

## Options bridge

The supervised bridge uses only exact prospective matching with the timestamped reported OPRA ledger; the Moomoo order book provides provider receipt times, not an exchange quote timestamp. It reads the ledger at the original decision cutoff. For a canonical prospective bundle, an eligible contract must:
- match exactly one OPRA entry (contract id, bid/ask, sizes, exchange time and receipt time);
- have an original, explicitly declared rights/quote/deliverable attestation and source_id `alpaca_opra_stream`;
- have the fingerprint presented in the stream's read-only API, bound to the raw ledger event by SHA256;
- pass the existing quote-integrity, regular-session, freshness, IV and product metadata gates.

The external evidence producer must supply the actual query, verified underlying quote, matured historical stock and IV analogs and independently sourced contract metadata at the original decision vintage. The bridge never sets attestations, derives exchange time from receipt time or rebases decisions. Reconciled contracts alone enter the existing empirical 60/390/780 regular trading-minute ranker. Results are research-only, frozen by input and logged separately; no promotion to canonical research alerts. The legacy canonical engine/alert gates remain unchanged. A successful metadata match is not independent vendor authentication. The separate pricing bridge remains blocked on this user's current setup until a timestamped OPRA entitlement (or an appropriately engineered equivalent) and the required evidence bundle become available.

## Acceptance checks

1. Keep the terminal and OpenD running overnight (sleep or shutdown stops local workers). Open Next session. Confirm exact captured times and source statuses.
2. Open SPY and NVDA on 24H. Verify overnight coverage against broker, distinguish zero overnight bars from a closed market, and hover/zoom.
3. Test Friday evening/weekends and feed failures; no stale data is mislabeled as new.
4. Next regular session, inspect the bridge's timestamp/metadata gate. No options ranking is emitted on missing real data, and no execution is authorized.
5. Run `python -m unittest discover -s tests -v` and `python scripts/check_ameiva_ui.py`.

Official source references: Moomoo request_history_kline and get_order_book docs, Federal Reserve RSS directory, ECB RSS directory, BOJ RSS directory, WTO RSS gateway. The public feeds and OpenD live response still require acceptance on the user's Windows machine.
