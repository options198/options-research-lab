# R46 · Adaptive direction experiment

This is a private prospective research comparison. Existing trading policy remains PASS. The experiment never updates Qwen parameters, chooses orders or promotes a strategy. It estimates next-session positive adjusted close-to-close return, not profit. A pre-open prediction may already know overnight news. Never treat the prior close as a fill.

## What changes as outcomes arrive

Each ticker contributes at most one versioned forecast before the target session opens. Mature observations come from later completed vendor captures. A revised prior close, missing bar or change in inputs cannot silently replace an earlier forecast. The experimental signals are trend spread, benchmark residual, structure direction, historical analog up fraction and an optional earnings reaction. Missing signals abstain. Votes are 0.4 or 0.6 for directional signs and bounded to 0.3–0.7 for empirical analog frequencies. These heuristics are uncalibrated.

The earnings feature tests continuation of a reaction, grouped by whether earnings and price agreed and whether guidance diverged. It needs a recent prospectively observed event and pre-announcement expectation metadata. This is a test inspired by a public trading concept. It cannot recover any trader's private rules. No social win is a training label.

For each signal and structural regime, take the most recent 120 eligible target days available by the basis-session close. Average squared directional error across names within each day. Before 20 days, give the signal weight one. Thereafter use one plus ten times accumulated daily improvement over a neutral 0.5 prediction divided by days plus 40. Bound weights to 0.5–1.5 before normalizing. These design choices are frozen under R46_DIRECTION_1. Changes require a new version.

## Read the validation panel

Compare the adaptive blend to neutral, equal weights and each leave-one-out blend on the same eligible rows. The first accepted pre-open Qwen direction for the frozen plan is optional. Test an experimental 25 percent Qwen contribution against the identical Python forecast. Uncertain leaves the score unchanged. Missing, filtered and late reviews never count as Qwen predictions. This selected subset may differ from the full universe.

The difference is candidate Brier loss minus reference loss, averaged by session. Negative favors the candidate on that sample. Counts and distinct dates matter. A small difference, a favorable regime or an isolated winning day is insufficient for promotion. Independently reproduce on untouched data with costs, correlated positions and missing exits before making financial claims.

The existing research ledger stores learn_plan, learn_actual and learn_review. On the private backend, /api/feed-check exposes quant_ledger.learning. No backfill or paid request is made by this experiment. If a previously frozen forecast uses an earlier data fingerprint, a refreshed dossier will not attach that forecast as current.

## Weekly review

On the first day, name the target and cutoff from memory. On day three, compare the blend with one signal removed. On day seven, explain one wrong direction and one correct direction with a losing hypothetical option result. Revisit the same examples on days 14 and 21. Keep the original cases intact.
