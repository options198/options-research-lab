# Ameiva Intelligence | Founder Terminal
**Working brand:** Ameiva Intelligence · **Product:** Ameiva Terminal · **Planned domain:** ameivaintelligence.com

Release candidate 0.5.1-founder-rc1. Existing research module names, data paths and experiment IDs are intentionally retained for reproducibility. This does not assert domain registration or trademark clearance.

## Strategy Lab R4

Open **Strategy Lab** for the [scenario calculator, report lookup and prospective policy comparison](AMEIVA_STRATEGY_LAB.md). The calculator works offline. Learning requires new observations. All results remain research only.

## Founder quick start (Windows)
1. Download the complete repository ZIP while signed in to GitHub (this repository is private).
2. In File Explorer, right-click the downloaded ZIP and choose **Extract All...**. Do not run the launcher from inside the compressed-folder preview.
3. Open the extracted folder and confirm `START_AMEIVA.bat`, `requirements.txt`, and `start_ameiva.py` are together.
4. Install **64-bit CPython 3.13** if it is not already installed. Keep the Windows Python Launcher (`py`) enabled. Python 3.12 and 3.11 are also supported by this pinned release.
5. Double-click `START_AMEIVA.bat`. The launcher explicitly selects the newest supported interpreter (3.13, then 3.12, then 3.11), checks required packages, and installs missing requirements before starting. It will not use Python 3.14 or 3.15 for this release's pinned package set.

The launcher does not attempt an anonymous GitHub download because the repository is private. It checks all managed localhost ports for a healthy Ameiva instance before opening the browser, searches ports 8766–8790 for an available port, and never stops an unknown or pre-existing application. Logs: `%USERPROFILE%\\ameiva_terminal.log`. The market scanner and contract supervisor still run separately and must write their local files; the Ameiva launcher starts the Python research service plus its own context and chart workers. The web app listens only on loopback. The context collector and independent five-minute chart worker are private vendor-data research, not verified feeds. No simulated replacement data.

## Release scope
The terminal is organized into six focused workspaces: Overview, Research, Markets, Options, Validation, and System. The Overview runs one deterministic local research pass against the loaded snapshot at startup; Research supports follow-up questions through the read-only `/api/ask` route. Hosted model narration remains off unless explicitly enabled and selected. The interface surfaces actual Yahoo historical/news context, five-minute chart observations, the deterministic bull/bear review, validation results, source timestamps, and the exact blockers behind each PASS. It does not manufacture data when an input is missing. The header checks the Python backend and required research modules. See AMEIVA_RELEASE_RC1.md and AMEIVA_INTEGRITY_R1.md for exact readiness gates and the session/quote/reasoning/validation sprint. The old research README continues below.

## Opportunity Desk inputs
The default landing screen reads:
- `ameiva_latest_scan.csv` (preferred) or legacy `noesis_latest_scan.csv` for scanner watchlist observations.
- `ameiva_contracts_*.csv` (preferred) or legacy `noesis_contracts_*.csv` for raw contract observations.
- `ameiva_evidence_bundle.json` (preferred) or legacy `noesis_evidence_bundle.json` for canonical point-in-time contract research. An alternate bundle can be set with `AMEIVA_EVIDENCE_BUNDLE`.

The first two inputs support a watchlist and raw observations only. A canonical evidence bundle with current market, point-in-time catalyst, historical outcomes, scenario and option-chain evidence is required before the Python engines can produce a modeled contract shortlist. The dashboard never converts raw quotes into recommendations.

## Ask Ameiva
The default Assistant screen routes questions to the read-only Python research state via POST /api/ask. Each request rereads the current local files and canonical research results; no arbitrary Python execution, orders or independent live web browsing. Ticker aliases and a single-symbol follow-up are supported; the default narrator is deterministic and not a language model. Inspectable evidence and freshness warnings are included. Optional multi-step model research requires explicit server-side AMEIVA_ENABLE_LLM=1, OPENAI_API_KEY, AMEIVA_OPENAI_MODEL and per-question consent. This sends selected evidence to the OpenAI Responses API and may be separately billed. Check provider data rights and confidentiality before enabling it. No API call made by default. Do not put credentials in the repository. This is not a connection to your ChatGPT conversation history or subscription.

## Autonomous research RC1
See AMEIVA_AGENT_R1.md. Model research can request allowlisted Python tools and optional hosted web search with bounded rounds; local conversation persistence is opt-in, and old conversations are never current evidence. Canonical contract candidates are separate from generated narration. The market stream and flow readers require actual vendor data; no live subscription or API call was made during implementation. Prospective validation registers research cases before their target and tracks missing exits. Nothing here establishes independent profitability.

## Integrity and reasoning sprint R1

See [AMEIVA_INTEGRITY_R1.md](AMEIVA_INTEGRITY_R1.md). The local scanner is now XNYS-session aware, option rows are checked individually for quote provenance and contract identity, and the Assistant builds an auditable dossier with opposing-thesis review. Fresh prospective forecast distributions are frozen immutably and compared against unconditional and price-only baselines when timestamped outcomes are available. Metadata consistency is not independent authentication; quote midpoint outcomes are not fills. All decisions remain PASS.

## Historical research foundation | v0.1.0
Private research prototype, not a validated trading strategy or investment service. No orders, broker trading permissions, live deployment, or customer data. Python 3.10+; standard library only (Windows may require the `tzdata` package).

## Quick start
```
python -m unittest discover -s tests -v
python demo.py
python engine.py synthetic.csv --out synthetic_report.json
```
Synthetic fixtures intentionally contain a positive call-return signal and negative put-return signal; their output only tests software mechanics. They are NOT actual market history, a forecast, or proof of an edge.

## Files
- `engine.py`: validated quote schema, historical label construction, one comparable observation per session, matching features, liquidity filters, fixed-horizon replay, cost-adjusted P&L and probability diagnostics.
- `features.py`: deterministic 5-minute momentum, benchmark-relative strength and realized-volatility proxy, using only completed aligned bars. Not integrated into a vendor ETL yet.
- `rank.py`: research-only rankings for a separate candidate CSV, using earlier completed outcomes only. No automated trading.
- `collect.py`: read-only raw Alpaca OPRA chain snapshot and SEC EDGAR submissions fetchers; pagination, arrival timestamps, exclusive file creation. Credentials and live HTTP behavior not tested.
- `research/`: research hypotheses, validation requirements, sourcing and commercial roadmap.

## Data contract
CSV columns exactly match `Quote` in engine.py. `asof` is the decision/replay timestamp; `quote_at` and `feature_at` represent information actually available then, not a revised value or bar start time. All timestamps timezone-aware ISO 8601. `expiry` is actual contract expiration timestamp. `source` is `opra` or `synthetic`; independently audit real feed provenance. `iv` and `realized_vol` are decimals (0.35 = 35% annualized); momentum and relative strength are decimal log returns, `right` is C or P; `regime` is up/down/range. Prices per share; contract multiplier assumed 100; exclude adjusted contracts and nonstandard deliverables upstream. Bid/ask sizes in contracts. Input should contain every eligible contract at the designated decision time and exact exit time, including zero-bid and missing records tracked upstream. No midpoint fills.

Default experiment: 11:30 ET decision, 60-minute horizon, 2–21 calendar DTE, standard long calls/puts, no overlapping positions, one contract per decision globally. Fees $0.65 per side, $0.01/share extra slippage per side; configurable research assumptions, not broker quotes. Eligibility requires spread <=12%, positive bid, adequate size and fresh timestamps. At least 30 distinct earlier sessions; all labels from the past; one closest analog per day. Model's uncertainty penalty is a heuristic, not a confidence interval. No calibrated production probability. Thresholds are provisional, not tuned to real data.

Replay net P&L and drawdown reflect resolved one-contract trades only, not capital-constrained returns or intratrade drawdowns. Missing selected exits are flagged, never silently treated as winning trades; incomplete dataset blocks promotion. No exchange calendar, actual fill latency simulation, feature provenance enforcement, portfolio risk, corporate action processing or executable live pipeline yet. A zero bid is marked at zero conservatively, not a confirmed exit. No assertion that a positive backtest is attainable. Replay records selected candidates; comprehensive immutable logs for every PASS are a next-stage requirement.

## Data adapters (optional; no orders)
Set `APCA_API_KEY_ID` and `APCA_API_SECRET_KEY` locally via secret manager; do not paste keys into chat or commit them. An OPRA-entitled subscription is required for actual OPRA snapshots. `python collect.py chain QQQ raw/qqq.json`.
Set `SEC_USER_AGENT` to organization name and contact email, then `python collect.py filings 1318605 raw/tesla.json`.
Raw snapshots need normalization, entitlement verification and independent source reconciliation before joining the research panel. Neither adapter was network-tested in this environment. Historical data procurement and quote/bar ETL are blockers.

## Safety and validation
Do not deploy this into live execution. All outputs explicitly research-only; no production promotion code exists. Use point-in-time quote data, exchange calendars, contract reference history, fixed definitions, untouched test periods, walk-forward selection, baselines and robust uncertainty before paper trading. Keep research and trading funds separate. See research charter.

## v0.2 historical extension
See PHASE_II.md for the new EOD and intraday research pipelines and limitations. The original v0.1 engine remains separate.

## v0.4 adaptive research
See PHASE_IV_ALPHA.md, alpha.py and alpha_report.json. This is exploratory, not independent validation.
