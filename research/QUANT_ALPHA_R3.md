# Ameiva R3 — frozen alpha research plan (development; 2026-12-16 CT)

This branch stacks on Trader Intelligence R2 (#32). No changes to canonical forecasts, weights, execution or production. All 14 registry hypotheses and 13 quarantined claims remain separate from training. No claim of trader profitability. No raw social content or commercial rights inferred.

## Implemented research tools

- ameiva_alpha_r3.py: pre-release consensus vs matched reported actual with scaled surprise, aligned market reaction; independent historical-volatility American model price reference vs bid/ask; completed OHLC sweep proxy; paired frozen direction score with unresolved slots retained.
- ameiva_moomoo_capture_r3.py: local regular-session order book JSONL recording, per-code sequence, raw server receipt times, side sizes, rejected/locked flags, SHA256 manifest. No exchange timestamp or quote authentication inferred. No order context. Existing rights and entitlements must be confirmed locally; no purchase requested. No production calls made.
- ameiva_policy_r3.py: partial independently defined SPY minute RSI + sweep reversal benchmark (NOT complete Shen indicator), causal long-option bracket replay using next quote following trigger availability; existing fixed-time replay as baseline.
- tests/test_ameiva_alpha_r3.py: synthetic regression checks only. CI and independent review required before merge. A passing test does not demonstrate alpha.

## Precise local capture

Install supported interpreter and existing repo requirements, use a Python interpreter with a compatible moomoo SDK and tzdata. Open OpenD locally, confirm subscription and recording rights. During regular US equity session, run from repo root (example for stocks; append only real option codes retrieved from the vendor chain endpoint):
    py -3.13 ameiva_moomoo_capture_r3.py --codes US.NVDA US.QQQ US.SMH --seconds 600 --out data/regular_session_001.jsonl --confirm-existing-rights

Use a new output path each run. Do not assume the option symbol or multiplier. First obtain current static chain and verify expiry, strike, standard deliverable, underlying and quote entitlement; select fixed near-money calls and puts before recording; use documented security codes and preserve chain snapshot separately. Vendor receipt timestamps are not exchange quote timestamps. Raw captures never automatically pass canonical verified option gates. Assess per-side time semantics, independently synchronized clock, rights, exchange timestamps, missing and crossed quotes and coverage before replay. No unattended all-day operation or option feed verification claimed.

Moomoo documentation: https://openapi.moomoo.com/moomoo-api-doc/en/quote/get-option-chain.html ; https://openapi.moomoo.com/moomoo-api-doc/en/quote/update-order-book.html ; https://openapi.moomoo.com/moomoo-api-doc/en/quote/sub.html .

## Frozen experiment register (proposed, not fitted)

| ID | Experiment | Comparator | Inputs/acceptance |
|---|---|---|---|
| A01 | Sam-inspired surprise-conditioned response | unconditional and price-only | prerelease consensus and uncertainty vintage, matched period/basis, actual, aligned pre/post spot; rolling mature outcomes; CRPS/Brier and magnitude error |
| A02 | Independent volatility-reference residual | quote-IV pricing, moneyness/DTE liquidity control | historic vol reference generated without target quote, quote provenance, spot, carry, full chain; compare net return incremental to matched baseline; residual not expected profit |
| A03 | Daily relative strength vs recent continuation/fade | legacy R2 and no-trade | exact completed 5/15/30m aligned bars, same scheduled slots; genuine opening gap must use prior close/open separately; R2 labels are relative-strength fade/recovery, not measured opening gaps |
| A04 | Sweep/reclaim and retest | simple prior-range breakout | contiguous bars, frozen prior range, completed trigger; retest requires separately versioned second-event policy, not implemented |
| A05 | SPY minute RSI+sweep partial benchmark | fixed reversal and unconditional | verified minute bars, eligible 0DTE contracts, official session, actual bid/ask; full proprietary score unavailable; no claimed replication |
| A06 | Contract choice | same-direction fixed near-money baseline | freeze complete candidate list; existing canonical scenario/contract engine; compare expiration, delta, liquidity, joint stress EV and risk; no new optimization fitted here |
| A07 | Exit policy | fixed horizon, identical entry | complete quote path, costs, bracket trigger availability, subsequent quote; staged exits/rolling require additional implementation |
| A08 | Prospective profitability | no-trade and frozen strongest simple baseline | full scheduled slots, PASS and missing entries/exits, no hindsight; day-clustered confidence intervals and multiple testing; no independent sample acquired |

## Validation sequence

1. Freeze exact commit, source and data schema, allowed universe, slots, cost assumptions, hypothesis definitions and exclusions before seeing test outcomes. Dec 16 scanner session is development-only; no reuse as holdout. Verify benchmark alignment, session boundaries, true opening gaps and calendar early closes.
2. Acquire independent licensed historical data; separate event vintages, underlying OHLC, quote/order-book and reference data. Audit coverage and missingness before outcomes. Document source rights. Do not fabricate rows, use yesterday's quote as today's, or infer fills from peaks.
3. Fit mature prior observations only. Compare unconditional, price-only, catalyst, combined models on matched slots. Run ablations, stress costs, volatility and execution lag; keep missing outcomes unresolved, include abstention.
4. Lock independent holdout and later prospective paper sample. At least 30 distinct sessions for descriptive direction test; proposed minimum 60 distinct sessions and 100 resolved paper entries for promotion review, not sufficient by themselves. Select all thresholds before holdout. Independent reviewer checks statistical power, concentration, multiple testing, regime and drawdown, exact chronology and provenance.
5. Require positive net expectancy after stressed costs with a positive lower uncertainty bound and improvement versus prespecified baseline; monitor full risk and downside. Reject if missing exits, incomplete feed coverage, drift or no improvement. No production promotion in R3.

## Seven-day sprint (repeat with progressively harder unseen sessions)

Day 1: regular-session capture, audit clock semantics, entitlement, per-contract coverage; test no stale fallback. Explain spread/age/latency difference.
Day 2: prerelease earnings exercise; record consensus vintage and bear/base/bull theses before actual; compare surprise and reaction after release. Separate issuer guidance from analyst consensus.
Day 3: freeze relative-strength hypotheses; replay an unseen regular session; contrast true gap versus daily relative and recent returns.
Day 4: label sweep/acceptance on completed bars before outcome; evaluate both genuine and failed breakouts; compare simple baseline.
Day 5: compare identical-direction option contracts with historical-vol reference, stress IV, spread and time; freeze selection before exit.
Day 6: blind validation with untouched sessions and all PASS/unresolved slots; no tuning after seeing labels.
Day 7: error taxonomy: data, thesis, direction, magnitude, timing, IV, contract, execution and exit; write Feynman explanation and one falsifiable change; revisit errors at +1/+3/+7/+14 days; version changes and reserve new holdout.

Weeks 2–4: expand catalyst and quote coverage, build feature-ablation panels and contract policy comparison. Weeks 5–8: market structure, regime and benchmark sensitivity, option-path replay and risk analysis. Weeks 9–13: independent frozen holdout and prospective paper evaluation; daily review, weekly ablation, monthly independent checkpoint. No guarantee of profitability or top-percentile performance.

## Remaining blockers

No actual regular-session option capture in this environment, no independently verified feed, no genuine historical option archive newly acquired, no fitted R3 models, no full Shen proprietary score, no calibrated probabilities, no prospective profitability validation. No live prediction weights or local Windows installation changed. R3 components are research entry points, not yet Assistant/decision-packet integrations.
