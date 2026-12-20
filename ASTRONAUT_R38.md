# R38 — existing quantitative models and local Qwen

This is an additive patch to R37's recovered worker. No new data plan, model
download, account creation, environment installation, or trading API.
The existing watchlist and cached historical data are retained.

## Deterministic research
- Existing causal endpoint trend and sector residual models run on actual
  cached adjusted completed daily bars. Validate contiguous exchange sessions,
  capture time and exact symbol/history generation.
- Daily-only EWMA/22-session variance and existing GARCH optimizer produce a
  close-return-variance research reference. QLIKE comparisons on earlier
  reconstructed observations are exploratory, NOT independent holdout results.
  This does not masquerade as the separate intraday RV model or IV forecast.
- Stock-only matched 1-/5-session historical return distributions have mature,
  nonoverlapping selected outcomes; no made-up IV or earnings labels. Analog
  frequency/quantiles are descriptive and uncalibrated.
- Freeze per-symbol next-session forecast in local SQLite only before target
  market opens; deduplicate; resolve only from later actual completed adjusted
  observations. Show MAE against unconditional and zero baselines, QLIKE for
  each variance model. No fabricated or retrospectively frozen outcomes.
- Joint return-IV, catalyst, premium-residual, empirical contract and ensemble
  promotion remain gated by their specific evidence and validation requirements.

## Operational integration
- A separate low-bandwidth worker processes already cached bars, persists per
  symbol, rotates failures, and recomputes when stock or benchmark generation
  changes. No additional market-data requests.
- Existing R5 synchronized-market and R2 trader-hypothesis engines contribute
  aligned recent ticker/benchmark momentum and market tape regime only when
  an exact recent regular-session bar is available; no stale fallback.
- Each runtime Qwen review waits for exact-symbol computed evidence, must cite
  the quantitative source and supply a dedicated model assessment; the real
  Ollama generation receipt gate remains mandatory. Prior R37 text does not
  count as current integrated model review.
- /api/feed-check and the desk distinguish daily history, computed models,
  actual model-backed Qwen receipts, and actual settled prospective observations.
  A generated receipt proves local inference, not predictive accuracy.
- Market closed => current completed history, no claimed live quote.
- PASS / no execution everywhere.

CI uses synthetic fixtures (not market performance) to check chronological
gates, 47-symbol scheduling, freeze/settle, and Qwen rejection of missing model
evidence. Actual Windows Qwen and broker inference are externally unverified.
