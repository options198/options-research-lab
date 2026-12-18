# Astronaut Options Intelligence — R29 integration candidate

Tracking: issue #62. Created December 18, 2026. Research only; PASS/no execution.

## Integration boundary
- Main at bdbde476f758cb530958f5502c27e51f9539e3ff; R28 parent 82ad9c4f9119bfd68cf11dd5038b3a47a1c29a7c (PR #58); R27 parent ea72e622c6bbd4cf684cceab665327d78449c082 (PR #57). Common ancestor R24 1e2273450aea8a3264f08171368485f5338aa64e. Main is ancestor of each.
- Do not independently merge stacked ancestors. Reconciled both release lines: 24H OpenD / explicit fallback plus EXT Yahoo-only chart, UTC-aware chronology, cache isolation, packet evidence gating, R28 readiness and scenario monitor. R26 calendar brief retained separately from R28 background brief.
- Canonical scanner observations are selected once per report, hash-identified, duplicate/future/invalid rows quarantined, and used by desk, tape, and research. The ticker endpoint separately labels its independently requested vendor chart and canonical scanner observation; differing snapshots are not falsely described as synchronized.
- Coverage and synchronized scanner-equity breadth are measured; not represented as market-wide breadth or verified quotes. The overview no longer silently replaces canonical market observations with supplemental scanner reads.
- No paid service, execution, model promotion, historical baseline/holdout modification, or access to local Windows data. Existing machine-facing Ameiva IDs and paths retained for compatibility.
- #30 and #31 remain blocked: separate strategy-lab line overlaps core runtime and validation; preserve its exact heads; reconcile its unique modules/holdout and test policy semantics in subsequent review. #36's updated tree is byte-identical to existing R7 ancestor bea2fc8b81c77ef2baad69cb1b234c354b829919 (not an assertion that its head is an ancestor).
- All 319 unique blobs of the seven relevant trees were downloaded and checked against Git blob SHA. Local compilation/JS checks plus 25 targeted tests pass. Full regression attempted on Python 3.12: 265 discovered, 48 errors and 1 failed (calendar dependency unavailable; HTTP bootstrap terminated). This is not full validation. GitHub CI and independent reviewer required.

## Per-PR inventory
| PR | Exact observed head | Exact-head push CI runs observed before integration | Disposition in candidate |
|---|---|---|---|
| #30 | `f3572f35ff5ad2611abfe1e68cc261c5d918aac2` | 49957128137: success | BLOCKED: divergent strategy-lab runtime (preserved separately) |
| #31 | `745866b26d1367eab97187d54bbfebc943b1b7a5` | 49969974773: success | BLOCKED: divergent strategy-lab runtime (preserved separately) |
| #32 | `2926992316b1056f4753f58402763dce6a3c3620` | 49977388746: success; 49975994392: success | Ancestor of R28 parent |
| #33 | `5e014940697f262175d73e9f20c0c6ae7251195f` | 49985476961: success; 49977814947: success | Ancestor of R28 parent |
| #34 | `cf58851376dc2251394be608ec0e2ac829428040` | 49987565106: success; 49985905988: success | Ancestor of R28 parent |
| #35 | `ce68f00fef11ac31af02cf19a030948a9373ed85` | 49999345115: success; 49988035425: success | Ancestor of R28 parent |
| #36 | `3bd0de2b45afd5fbaf57cbe7d9a98c7034873f2e` | 50349148840: success | Superseded content: exact tree identical to R7 base |
| #38 | `fe3cf377a3c76264ef5cb7688c9b5e7592806ef0` | 50041607140: success; 50030191219: success | Ancestor of R28 parent |
| #39 | `efb6cd6d89672e5521749bdfe58d95e9ce21195a` | 50051362690: failure; 50041650133: failure | Ancestor; superseded failing state by green #41+ |
| #40 | `70127d5ee578f81c1a7df90da52a3aecb4cd930f` | 50062120643: failure; 50051418373: failure | Ancestor; superseded failing state by green #41+ |
| #41 | `470ac535700627432dc4bd616a9539788cc7d026` | 50098901935: success; 50062132239: success | Ancestor of R28 parent |
| #42 | `b00c2065891257b074c68c59c8280de1b22f42da` | 50103525150: success; 50099980361: success | Ancestor of R28 parent |
| #43 | `2a8b75a015cff151e3958b14164465146b4d4383` | 50122670841: success; 50104369657: success | Ancestor of R28 parent |
| #44 | `acd1d70bbdfcdbfa19495476e91527c0cd5784f1` | 50125461365: success; 50123858668: success | Ancestor of R28 parent |
| #45 | `7eedf954b7875530ae3d6f4dfa2ef8864afa4e69` | 50137769519: success; 50125503609: success | Ancestor of R28 parent |
| #46 | `3a86823b8e349a7c13cd6fdb2119da77e7a33909` | 50140259988: success; 50137807384: success | Ancestor of R28 parent |
| #47 | `9689893be30f4cca9a00232e6bcd09bba2458bd5` | 50148608929: success; 50141313656: success | Ancestor of R28 parent |
| #48 | `de3b2710020420928e32744cb9fb0cbc0241cf60` | 50161171383: success; 50148661564: success | Ancestor of R28 parent |
| #49 | `00584109eb986918bc0a337ee3e2976b8bf99d6e` | 50171224290: success; 50161210832: success | Ancestor of R28 parent |
| #50 | `137a1c7084548b48d0a64790a1c5ee0d91f835f2` | 50176464165: success; 50171257355: success | Ancestor of R28 parent |
| #51 | `34dea0c2bb0e271c84f0b798cf24191203cbd4f6` | 50179573600: success; 50178013028: success | Ancestor of R28 parent |
| #52 | `bc1beb503bb0531374afb45850e740a25e3b5baa` | 50192614395: success; 50179995173: success | Ancestor of R28 parent |
| #53 | `05ece095f24f2da623a99e0c5a9b6e8912ec7155` | 50204922907: success; 50193136721: success | Ancestor of R28 parent |
| #54 | `1e2273450aea8a3264f08171368485f5338aa64e` | 50246737900: success; 50216163085: success; 50204926471: success | Ancestor of R28 parent |
| #55 | `a009a36b4d516876f9406f7b86d2ed73d840a11b` | 50246149667: success; 50216187204: success | Integrated by R27 parent and manual reconciliation |
| #56 | `4e29c5b77e580102e01af0efe660ac74e3bfb3f5` | 50246554429: success; 50246173895: success | Integrated by R27 parent and manual reconciliation |
| #57 | `ea72e622c6bbd4cf684cceab665327d78449c082` | 50246560816: success | Integrated by R27 parent and manual reconciliation |
| #58 | `82ad9c4f9119bfd68cf11dd5038b3a47a1c29a7c` | 50349408161: success | R28 runtime parent |

## Acceptance sequence
1. Exact-head CI and independent source review; no merge into main until gates met. Reconcile #30–31, verify no trader hypotheses/baselines/holdouts lost.
2. Test cross-endpoint snapshot identity, timestamp/duplicate/stale gates, actual Windows startup and OpenD existing entitlements. Capture timestamped synchronized equity bars and genuine option identities/books; keep read-only.
3. Collect contiguous regular-session bars to calculate VWAP estimates, historical realized volatility and relative strength; distinct breadth universe and macro timestamps. Option pricing/Greeks/IV only with verified inputs, declared assumptions and model.
4. Connect canonical snapshot and independently attested option quotes to deterministic evidence producer, catalyst expectation/reaction, and nonblocking local inference. No stale or synthetic packets become alerts. Retain immutable forecasts and settlement evidence.
5. Independent walk-forward and prospective evaluation, costs, uncertainty, sample counts; separate exploratory and validated results. Confirm Windows supervisor and authenticated mobile access (do not expose localhost publicly).
6. Run actual data smoke test on Marlon's Windows host; never treat this cloud CI as a vendor entitlement or profitability test.

## Remaining limitations
The new ID identifies scanner content, not a complete synchronized multi-source market snapshot. Cross-request changes may produce different IDs. A persistent atomic shared observation store, complete source provenance, wide-market breadth, real-time macro/option entitlements, broker portfolio reconciliation, and secure phone connection remain outstanding.
