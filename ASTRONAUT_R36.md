# Astronaut R36: ticker intelligence and zero-cost data

R36 extends the existing supervised desktop, not a new installation. It preserves the
R35 data cache and the previous execution gate (PASS). Run the pinned in-place updater
from the existing Windows checkout. No model pull, pip install, account creation,
subscription purchase or orders are performed.

## How to verify
- GET /api/feed-check: ticker_ai_coverage.expected / ever_reviewed /
  latest_history_reviewed / fresh_dual_reviewed; each symbol's last attempt and status;
  free_broker_data.stock_recent, option_recent, archived_snapshots, historical_bars;
  ticker_worker state. A running process, successful model probe, and fixture tests do
  not count as real Qwen market analysis.
- GET /api/research-cache: per-symbol quantitative historical context and receipt-backed
  Qwen evidence references, generated-token count, model tag, response hash, timestamps.
- The desk displays stale/prior model interpretations separately, not as fresh live analysis.
  Model completion can be slower than the 120-second market freshness window. No
  guarantee of simultaneous fresh inference across 47 symbols.
- The local Qwen worker chooses the oldest attempted ready ticker, continues after a failure,
  persists provenance, and requires daily evidence and each supplied current stock observation.
  Local Ollama response must include the requested Qwen tag, done=true and positive eval_count.
  Historical-only inference remains possible while closed or when live access is unavailable.
- Daily cache: actual Yahoo vendor observations for configured 47 symbols, adjusted returns
  and relative trend; completed session data remains separate from recent provisional bars.
- Existing-rights local Moomoo OpenD: one batch of 47 stock snapshots approximately every
  20 seconds during regular sessions; rotate one option chain per minute, near-ATM
  calls/puts across up to three expiries. Preserve actual reported timestamps, IV percentage,
  Greeks, OI, prices and sizes. Provider snapshot update time does not establish individual
  bid/ask exchange event time. The archived snapshots are not independently verified NBBO.
- SQLite append-only option snapshot archive plus active-contract daily OHLCV requests:
  at most one newly attempted contract per UTC day and a maximum of eight attempts per
  rolling seven days; provider quota is shared and access may be denied. No expired-chain
  backfill or comprehensive OPRA history claimed. Local storage boundary: 250 MB for this
  additional archive, 1 GB minimum remaining free space; existing archives untouched.
- Exact-ticker Qwen input also includes selected timestamped broker contract observations,
  bounded active-contract historical daily bars where collected, and optional Alpaca
  indicative context when broker snapshots are unavailable; requires citation of each
  available option evidence group. Free Alpaca indicative support stays optional and uses only existing credentials.
  Indicative quotes are derived and cannot substitute for actual OPRA.

Official source references:
- https://openapi.moomoo.com/moomoo-api-doc/en/intro/authority.html
- https://openapi.moomoo.com/moomoo-api-doc/en/quote/get-market-snapshot.html
- https://openapi.moomoo.com/moomoo-api-doc/en/quote/request-history-kline.html
- https://docs.alpaca.markets/us/docs/historical-option-data

Private research only. Actual Windows runtime, active account entitlements, and actual
Ollama inference must be checked on the owner's machine. Tests use simulated model and
broker responses; they do not validate predictive returns or strategy profitability.
