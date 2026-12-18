# Ameiva R28 — in-place research operation

R28 extends R27; the existing R26/R27 Windows installation can be patched in place. The
environment requirement hashes and user's market journals are unchanged. Use the preopen
launcher with already-authorized Moomoo OpenD research and local Ollama qwen3:4b-instruct.
No commercial OPRA subscription, hosted API, order submission, or new data purchase is enabled.

- The bounded Moomoo stream rotates SPY and one fresh scanner symbol (up to 16 contracts);
  pushes and initial polls remain distinguished. Local receipt age is not exchange quote age.
  Exact contract-matched market snapshots supply reported standard-contract metadata,
  bid/ask, IV, and Greeks when the provider returns them.
- A ten-second research worker uses historical vendor 5-minute underlying bars (up to 60
  days, complete sessions, nonoverlapping outcome paths). It compares current reported ask
  with an intrinsic-value proxy at today's or the next regular session's close, subtracts
  explicitly assumed costs, and computes baseline and momentum/intraday-conditioned
  scenario means, sample frequency, downside quantile, and winner-removal stress.
- Only current fresh stock/contract inputs, reported standard 100-share metadata, bounded
  spreads, adequate samples, and positive baseline/conditional/stressed means can qualify
  for INVESTIGATE_UNVALIDATED. No live orders or canonical trade recommendations result.
  Statistical calibration, independent quote verification, true option price histories,
  actual exercise/settlement, early exit, costs and actual fill validation are unresolved.
  Long options can lose the entire premium. Current scenario values are not verified EV.
- Every qualifying or nonqualifying computed contract scenario is frozen once per five-minute
  contract bucket in a new local SQLite journal; later underlying-close proxy resolution is
  observational, not a historical options backtest or verified P&L. Stale/mismatched books
  immediately lose current status. Low storage stops new journal writes.
- Readiness: /api/readiness, /api/scenario-research. When fresh qualifying scenarios are present, the scheduled regular-session local brief prioritizes their countercases (five-minute cache; fifteen minutes overnight). The desk and local AI use the same
  evidence and distinguish unvalidated scenarios from the strict canonical options gate.
  News and stock scanner continue under their existing supervisors across supported sessions;
  extended-hours equity coverage depends on vendor availability, option screening is regular
  session only.

A live Windows acceptance run is necessary: connected terminal, fresh scanner, actual Moomoo
push receipts, local model inference, news freshness and scenario state. All tests are software
checks, not trading performance. A missing source, exchange-time authorization or evidence
must remain visibly missing; no fabricated price, history, probability or alpha is substituted.
