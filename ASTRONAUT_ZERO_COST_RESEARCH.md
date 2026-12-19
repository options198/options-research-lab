# Astronaut — zero-cost in-place repair

This patch extends the actual R34 checkout, preserving its journals, Moomoo research,
existing Windows watchdog and terminal. No dependency changes, paid-provider activation,
cloud model calls, purchase, order, or new terminal installer.

- Background research independently publishes each ticker's completed-session data,
  using the already-installed private Yahoo connector. It retains successful observations
  when requests fail and stores daily bars locally. Adjusted returns and the actual
  unadjusted completed close are separate. Missing sessions truncate research samples.
  The overview leads with per-stock data regardless of the regular session.
- Qwen selects a locally installed tag at startup (no pull) and the bounded exact-symbol
  worker produces cited local interpretations on actual numeric evidence. Model absence,
  failure and partial coverage remain visible. Quantitative fields are Python outputs.
- Existing Moomoo raw callbacks, their receipts and listed contract history remain
  observational. API rights and timestamps are not inferred from the app subscription.
- Optional existing Alpaca credentials allow the documented free **indicative** snapshot
  endpoint exclusively. It is a modified quote feed, never OPRA. Its local SQLite archive
  keeps observed indicative quotes and a bounded delayed historical aggregate-bar sample for observed contract IDs, not a complete historical bid/ask chain. Missing credentials produce
  zero requests. No data plan enrollment or hosted trading endpoint.
- Stock and options observations, news, model output, and alert eligibility remain separate.
  All canonical PASS and no-execution gates are unchanged.

## No reinstall update
The pinned `update_r35.py` runner requires the current Git checkout and existing Python
3.13 Moomoo-enabled environment. It runs tests from a local staging directory, gracefully
stops only the existing owned worker, fast-forwards via an exact detached commit, and
restarts the existing launcher. No downloaded release archive. It refuses tracked edits
and incompatible ancestors. The local app's health endpoints distinguish process liveness
from observed stock data and Qwen inference.

## Acceptance
- Source: completed daily bars returned for the covered symbol, with source/session.
- `/api/research-cache`: coverage, errors and exact-symbol local model output.
- `/api/desk`: same cached observations and unchanged current-contract research gates.
- `/api/feed-check`: receipt archive, news/source status, free research and local Qwen.
- Real OPRA quotes and complete historical bid/ask chains remain unverified and are NOT
  supplied for free by this patch. Yahoo personal research rights and provider terms
  apply; no commercialization or redistribution entitlement is implied.
