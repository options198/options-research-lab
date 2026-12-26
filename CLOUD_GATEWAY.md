# Astronaut read-only cloud data gateway
This is an additive adapter, not a replacement for the Windows/OpenD or quantitative engines.
Every result stays research-only and PASS; snapshot timestamps do not independently authenticate
individual prices, books or Greeks. Never route to trading.

## Existing Render service
Service: astronaut-market-intelligence, existing free plan. No new resource required.
Set Settings > Build & Deploy:
- Build command: `pip install -r requirements-cloud.txt`
- Start command: `python -m cloud_gateway.service`
- Health check path: `/healthz`
- Keep the free plan; select Python 3.13 using `PYTHON_VERSION` if needed.

In Environment add these independently, without sending them in chat or committing them:
- `MOOMOO_APP_KEY`: AppKey ID (quote permission only; rotate previously exposed credentials as appropriate)
- `MOOMOO_PRIVATE_KEY`: entire Ed25519 PEM private key, including begin/end markers (multiline)
- `ASTRONAUT_GATEWAY_TOKEN`: unrelated long random secret from a password manager, at least 32 characters
- Optional `ASTRONAUT_ARCHIVE_ENABLED=1` only if private research retention is permitted.
- Optional `ASTRONAUT_ALLOW_OPTION_HISTORY=1` enables explicit contract history reads; quotas apply.
- Optional `ASTRONAUT_DATA_DIR`: existing approved private archive directory, defaults to /tmp/astronaut-data.

Do not enable trading scopes or create paid resources. A free instance sleeps, and its filesystem
is ephemeral. SQLite receipts are not a durable archive on this plan. Verify licensing/retention
rights before turning archival on. There is no public quote display or redistribution.

## Endpoints
GET /healthz (public: process liveness only)
All /api endpoints require Authorization: Bearer <ASTRONAUT_GATEWAY_TOKEN>:
- /api/permissions : current authenticated provider entitlements
- /api/scan : one 47-symbol snapshot; missing symbols explicit; daily vs open returns, provider
  day VWAP, universe-only breadth when synchronized, benchmark relative returns
- /api/options?symbol=QQQ : standard contracts within 14 days (chain endpoint returns at most
  20 expirations); up to 40 nearest-strike contracts sampled, not a complete live-chain sweep.
  Premium and Greek fields are observed, not independently reconciled. Contract timestamps and
  underlying synchronization must be proven before utilization in the existing forecast system.
- /api/history?symbol=QQQ : most recent 90 daily bars; realized volatility on 21 continuous
  completed sessions, unadjusted; split adjustments not verified. Optional exact vendor option code.
- /api/macro : Treasury official daily yields, Cboe daily VIX close when available, official release
  calendar links (not parsed calendar events).
- All caches are explicitly labeled and cached snapshots have fresh count zero.

Call /api/permissions first. Confirm US permissions and compare 6 symbols against Moomoo or Webull.
Next check /api/scan for 47 observed/fresh vs requested. Inspect QQQ options and history. Never
call delayed/closed snapshots live, nor treat returned midpoints as fills. Independent verification,
separate quote timestamps, historical option coverage, corporate actions, exact scheduled economic
events, durable storage, and full option sweeps are unfinished gates. Hourly consumers should
authenticate from their own secure environment. Existing ChatGPT automation cannot consume
private credentials from Render automatically. Do not put the gateway token in automation prompts.

## Source documentation
- https://open.moomoo.com/api/overview/getting-started
- https://open.moomoo.com/api/quote/realtime/market-snapshot
- https://open.moomoo.com/api/quote/derivatives/option-chain
- https://open.moomoo.com/api/quote/basic-data/history-kline
- https://open.moomoo.com/api/overview/rate-limit
- https://open.moomoo.com/api/quote/basic-data/permissions
- https://render.com/docs/configure-environment-variables
- https://render.com/docs/deploys
- https://render.com/docs/health-checks

## Test
`python -m unittest discover -s tests -p test_cloud_gateway.py -v`
Tests use synthetic inputs and disposable signing keys; no authenticated provider test or real
order was performed. HTTP authentication tests use local loopback only.
