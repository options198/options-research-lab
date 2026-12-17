# R4 Adaptive Intelligence — research only
Stacked on R3 (#33), which depends on R2 (#32). Both prior branches passed their latest observed CI. No main merge, production or orders. No social-media claims become labels.

## Changes
- ameiva_calibration_r4.py: fixed-bin, distinct XNYS-session-day weighted calibration, minimum 20 days per bin, one-day label embargo, model identity and content digest, chronological out-of-fit application, matched Brier/log-loss evaluation, missing and unmapped cases retained. This extends rather than replaces validation_diagnostics.py. No fitted real map or calibrated market probability produced.
- ameiva_structure_risk_r4.py: prior-level sweep then subsequent retest then separate completed close confirmation; contiguous bars and availability order checked; no same-bar sequence inference or duplicate reissue. Joint portfolio stress scenarios, conservative sum of long premium risks, issuer and sector concentration, explicit caller limits. No connected account data or position sizing.
- ameiva_learning_r4.py: scheduled-cohort error flags (direction, interval miss, IV direction, missing, pending); no causal attribution, no automatic retraining.
- ameiva_policy_r3.py: materialize one-pass iterables; forbid bracket decisions using quotes with event times before modeled entry availability; reject ambiguous receipt order. This is a conservative quote proxy, not a fill model.
- tests/test_ameiva_adaptive_r4.py: synthetic regressions, not evidence of alpha.

## Next gated experiments
1. Actual capture: install/run R3 recorder on Windows during regular session; select real codes from entitled option chain; audit timestamps, complete coverage, legal recording and historical access. No current market quote is inferred from stale after-hours observations.
2. Sam catalyst priority: source prior consensus vintages, guidance, real release times, align reaction with benchmark; distinguish issuer guidance from market consensus. Fit competing distributions on mature data only. No assumed relationship between surprise and price movement.
3. Independent option volatility reference: fit and validate a historical volatility model independent of target option quote; test residual predictive increment against DTE, moneyness and liquidity control. No cheap-premium rule.
4. Compare R2 daily relative fade, true opening gap, R3 sweep and R4 retest on identical predeclared opportunities. Freeze trade direction/expiry before outcome; include misses and PASS. Dec 16 scanner is development-only.
5. Compare RSI-only, sweep-only, RSI+sweep, and subsequent confirmation; no claim to reproduce Shen's proprietary scoring.
6. Compare canonical ranker against fixed near-money/expiry baseline; freeze candidate universe, cost assumptions, quote paths and joint scenarios. Test bracket/hold/partial/trailing with identical entry; only bracket/hold currently implemented.
7. Evaluate calibration using genuinely later sessions. Use Brier and log loss, coverage and sample-size disclosures. Distinct day threshold is necessary but insufficient. Fixed bins are an exploratory choice; avoid refitting on test outcomes.
8. Require independent provenance, full scheduled cohort, resolved labels, net P&L and cost stress, day-clustered uncertainty, baseline improvement, prospective validation and risk review before any promotion. No new live authorization.
9. Every error flag becomes a hypothesis, not a parameter update. Reproduce, isolate, preregister a challenger, test on new data, reject or retain. Review at +1/+3/+7/+14 days.

## Known blockers
No independently acquired historical option paths, no regular-session capture from user's machine, no real fitted R4 calibration or risk scenario probabilities, no canonical assistant/prediction integration of R3/R4, no external review, no actual performance claim. R4 calibration/evaluation and error review need adapters from the existing prospective ledger; standalone entry points only. Final CI and review before merges.
