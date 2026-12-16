# Data source register R1 — research-only

Base commit: `45fbf0d3159cd02a3b332d8defe8ac6659238264`
Work item: #18 · Branch: `research/data/source-quality-r1-20261216`
Review date: 2026-12-16
Scope: public source discovery and rights-aware ingestion design. No provider credentials, raw market data, subscriptions, or feed calls were used.

## Source register

| Domain | Source and access | What it actually supplies | Timing / point-in-time value | Rights and engineering disposition |
|---|---|---|---|---|
| Issuer filings / earnings | [SEC EDGAR APIs](https://www.sec.gov/search-filings/edgar-application-programming-interfaces) and [data.sec.gov](https://data.sec.gov/) | Company submissions history and standardized XBRL company facts; filing documents and 8-K earnings exhibits via EDGAR archives | SEC says submissions update as filings are disseminated (typical processing delay under a second); XBRL APIs typically under a minute. Preserve acceptance/filed timestamps and accession IDs. | Public API, no API key. Follow SEC fair-access policy and identify the client with a descriptive User-Agent. Filings are not consensus estimates; XBRL facts can be restated/amended. Do not treat current companyfacts as the value known at a past date without accession-level reconstruction. |
| Macro / rates / releases | [FRED API](https://fred.stlouisfed.org/docs/api/fred/) + [ALFRED vintages](https://fred.stlouisfed.org/docs/api/fred/alfred.html) | Macro observations, release calendars/metadata, series vintages and revision history | FRED default answers what is known now. ALFRED real-time periods and vintage dates can reconstruct what values were available on a historical date; initial-release output is documented. | Free API access requires a registered API key. Store series ID, observation date, realtime_start/end, vintage date, release ID and retrieval time. Never use revised FRED history as point-in-time training data. |
| Listed-options historical NBBO | [Cboe Option Quote Intervals](https://datashop.cboe.com/option-quote-intervals) | 1-minute/custom interval snapshots with NBBO price/size, OHLC, volume; optional IV/Greeks/OI; equity/ETF underlying bid/ask included | Historical availability stated from Jan 2012. Intraday files are delayed 15 minutes after each snapshot; daily files delivered overnight/early next morning. | Commercial product, not free bulk access. Samples are for evaluation only; purchase/license required for full history. Do not infer that a downloadable sample authorizes model training, non-display use or redistribution. Quote intervals are snapshots, not tick-by-tick order-book history. |
| Listed-options historical trades + prevailing NBBO | [Cboe Option Trades](https://datashop.cboe.com/option-trades) | Trade-by-trade OPRA-universe prints, price, size, executing exchange and prevailing NBBO; optional point-in-time IV/Greeks | Historical availability stated from Jan 2012; daily file delivery. | Commercial product. Valuable for trade/quote alignment and flow studies, but raw records remain subject to vendor/OPRA rights. Trade prints do not identify customer intent or opening/closing status absent additional reliable fields. |
| Public delayed options statistics | [Nasdaq Options Market Statistics](https://beta.nasdaqtrader.com/Trader.aspx?id=OptionsVolumeSummary) | Industry options volume/market statistics attributed to OPRA | Page states updated every minute and may be delayed at least 10 minutes. | Useful free public context, not a contract-level NBBO feed or historical chain. Capture page timestamp and retrieval time; never label as live. |
| Public exchange-level flow aggregates | [Nasdaq Options Trade Outline rule description](https://listingcenter.nasdaq.com/RuleBook/Nasdaq/rules/Nasdaq%20Options%203) and [Nasdaq Data Link NOTOI](https://data.nasdaq.com/databases/NOTOI) | Aggregate trade volume/quantity by origin categories and opening/closing direction; product description says 10-minute intraday updates and EOD next day | Intraday 10-minute intervals; EOD next business day; historical availability upon request per rule. | Product is described as for internal use only and exchange-specific. Not consolidated market-wide flow. Confirm contract and fees before use; no onward distribution assumed. |
| Public options-market aggregate | [Cboe U.S. Options Market Volume Summary](https://www.cboe.com/us/options/market_statistics/market/) | Exchange market-share and net premium/volume summaries | Current page labels data delayed at least 20 minutes and provides an as-of time. | Public aggregate context, not individual contract flow, NBBO or participant identity. Preserve as-of and observed-at times. Cite Cboe if republished. |
| Volatility benchmark | [Cboe VIX methodology and index resources](https://www.cboe.com/tradable_products/vix/) | Published volatility index methodology and benchmark context | Index level is a derived benchmark, not an option surface or realized volatility series. | Use as context only. For reproducible IV surface research, use licensed timestamped option NBBO plus underlying and rates/dividends; document calculation methodology. |
| News / catalysts | Issuer investor-relations releases, SEC 8-K/10-Q/10-K filings, and exchange/company event notices | Primary announcement text, filing exhibits, event dates and issuer-supplied guidance | Capture publication/acceptance timestamp, event effective time, retrieval time, source URL and content hash. Separate event time from when the information became observable. | Public reading access does not grant blanket republication rights. Store metadata and hashes; retain text only where permitted. Vendor news archives and redistribution require separate license review. |
| Equity prices / real-time NBBO | Exchange/SIP consolidated feeds and licensed vendors; public delayed exchange pages only for context | Real-time NBBO requires appropriately entitled consolidated data; vendor APIs vary by plan | Each record needs exchange/event timestamp, vendor receive timestamp and local capture timestamp. | No free source verified in this review that grants unrestricted, executable consolidated NBBO plus historical tick replay for commercial model use. Yahoo/yfinance-style adjusted OHLCV is not NBBO, not point-in-time corporate-action history, and should not silently enter execution or training paths. |

## Key legal / product distinctions

- OPRA defines "current" data as relating to transactions completed within the immediately preceding 15 minutes; data no longer current is delayed. OPRA says delayed data does not incur usage- or device-based fees, but that is not a blanket grant to redistribute any vendor's product or bypass vendor terms. See [OPRA](https://www.opraplan.com/).
- OPRA's non-display declaration explicitly covers investment analysis, portfolio valuation, risk management and automated trading uses. Obtain the correct vendor and OPRA permissions before any non-display or hosted workflow. See [OPRA non-display declaration](https://cdn.opraplan.com/documents/OPRA_Non_Display_Declaration.pdf).
- A public webpage, sample file, delayed quote, or free API does not automatically authorize bulk storage, model training, derived-data publication, commercial use, or customer display.
- "Flow" must remain an observed trade/quote classification with uncertainty. Premium alone does not establish institutional identity, buyer/seller initiation, opening/closing intent, dealer positioning, or informed activity.

## Minimum provenance contract

Every observation should retain: `source_id`, `dataset_id`, `license_id`, `rights_scope`, `feed_kind`, `symbol`, `contract_id` (where applicable), `event_at`, `published_at` (if news), `received_at`, `captured_at`, `decision_at`, `exchange_sequence` (if supplied), `payload_sha256`, and `timezone`. Never overwrite raw timestamps with normalized timestamps; store normalized UTC alongside source-native time and timezone.

The companion validator classifies timestamped quote snapshots for research freshness and fails closed on non-causal timing, naive timestamps and crossed markets. It deliberately never authorizes execution. It does not authenticate a vendor, entitlement, exchange sequence, or fill.

## Research priority / go-no-go

1. **Free first:** SEC submissions + accession-level filing archive for actual issuer events; FRED/ALFRED for macro release vintages; public Nasdaq/Cboe aggregate options pages for context.
2. **Historical options:** request Cboe Option Trades and Option Quote Intervals samples/specifications and written licensing quotes only after explicit purchase approval. Until then, do not claim complete historical NBBO, flow or IV surfaces.
3. **Real-time:** require written OPRA/vendor entitlement covering internal non-display research and any intended hosted/client display separately. Record feed delay, coverage, corrections, sequence behavior and outage policy.
4. **Earnings expectations:** no free, legally reusable point-in-time analyst-consensus vintage source was verified in this review. Do not backfill historical surprise using today's consensus. Use issuer guidance and reported actuals as separate evidence until licensed consensus vintages exist.
5. **Validation:** freeze source fingerprints and event eligibility rules before building learned event/IV distributions. Keep 2022 exploratory data out of training and do not train on social posts or private alerts.

## Primary references

- SEC EDGAR API overview: https://www.sec.gov/search-filings/edgar-application-programming-interfaces
- SEC access guidance: https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data
- FRED real-time periods: https://fred.stlouisfed.org/docs/api/fred/realtime_period.html
- ALFRED vintage archive: https://fred.stlouisfed.org/docs/api/fred/alfred.html
- Cboe historical quote intervals: https://datashop.cboe.com/option-quote-intervals
- Cboe historical option trades: https://datashop.cboe.com/option-trades
- Nasdaq delayed options statistics: https://beta.nasdaqtrader.com/Trader.aspx?id=OptionsVolumeSummary
- Nasdaq Trade Outline: https://data.nasdaq.com/databases/NOTOI
- OPRA data rights: https://www.opraplan.com/
