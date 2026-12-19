# BenBSP market structure research

The registry links @BenBSP to a level-rejection hypothesis. These thresholds are Astronaut experiments derived from the project brief. They have no authenticated trade archive or profitability endorsement. No social content is a model label. The engine has no order path.

## Runtime

The existing R38 worker computes an additional daily record for every symbol in the scanner list. Old rows refresh automatically. A local Qwen ticker job with require_quant=True receives the record under quant_SYMBOL and must return a structure assessment when ready. The worker retains source and generation checks. An explicit pattern conflict fails the job. This check catches specific contradictory phrases, not every reasoning error. The live R5 tape and R45 event inputs keep their existing freshness rules.

Inspect quant_models.coverage.computed_by_engine.benbsp, ticker_ai_coverage.benbsp_reviewed (matching model and daily input), benbsp_recent (within 30 minutes in the same session), fresh_dual_reviewed (separate live input check) and quant_ledger.benbsp. One queue may take longer than 30 minutes to review the universe. Do not count stale reviews as live coverage.

Run python verify_benbsp.py "$HOME" from the checkout with local Qwen enabled and the current completed-session cache populated under AstronautData. Run when the worker is idle. This opt-in diagnostic takes the model lock, sends one short constrained limitation question per ticker to local Ollama, and checks response shape, allowed labels and generation metadata. It creates no production receipts. Constrained choices are a connectivity and schema check only. Full narratives still require the standard queue.

## Experiments

* BEN-001 uses 20 and 60 prior adjusted sessions. Each channel projects extrema with a slope estimated from two half-window medians. The slow trend uses a two-ATR movement threshold over 20 sessions. Rejections use a quarter-ATR tolerance and compare consecutive three-session moves. Failed breaks point toward the midpoint. Continuations use one ATR. The observation bar never fits its own channel. Both boundaries crossed means unresolved.
* Reconstructed comparisons match setup and regime and use non-overlapping five-session outcome windows ending before the query. Immature cases have no label. Both barriers hit on one daily candle means ambiguous. Vendor revisions and scarce matches limit interpretation.
* BEN-002 freezes the pre-open structure and benchmark residual agreement, then records five-session outcomes grouped by setup, regime and agreement. A changed adjusted basis is quarantined. No automatic model promotion.
* BEN-003 attaches pre-existing structure to eligible R45 event cases. It compares two contracts held to the original horizon with one exited halfway through trading time and one held to the horizon. Both use the existing ask-to-bid cost policy and verified-metadata stream checks. It does not pick a replacement strike, infer a fill or change the original contract ranking. Missing quotes block the pair. No independent options performance has been established.

## Review exercise

Each week hide the next five sessions for a rejection, a breakout and a no-setup case. Write the countercase before revealing the path. Revisit failures after one, three and seven days. Compare benchmark-confirmed and conflicting examples within a regime. Keep later holdouts untouched.
