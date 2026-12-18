# Ameiva R26: local reasoning and existing-feed readiness

## Start on Windows

1. Keep the existing Moomoo OpenD app signed in on localhost port 11111. Confirm the account has permission for the private use and storage of the observations.
2. Install Ollama for Windows from https://ollama.com/download/windows if not already installed. In PowerShell run:
   `ollama pull qwen3:4b-instruct`
   This is an explicit local model download (about 2.5 GB); no hosted inference key is required. Hardware performance varies.
3. Extract this complete repository ZIP. Close the old Ameiva terminal normally (do not shut down OpenD). Double-click `START_AMEIVA_PREOPEN.bat` in the extracted folder. It uses the same existing user-profile data root, enables SPY/QQQ Moomoo research and local Ollama, disables the paid/hosted routes. Do not run two capture processes simultaneously. Keep PC awake.
4. Open Next session. Check Moomoo OpenD, local Ollama and the options bridge separately. If the local model is missing, the terminal continues in deterministic research mode. If it is installed, a background structured inference check runs. A model download is never automatic.
5. Open SPY in Ticker research, choose 24H, and ask a question that requires comparing evidence and a contrary case. The output must show LOCAL INFERENCE COMPLETED and a list of evidence topics; deterministic evidence remains separate. A background local research brief refreshes at roughly 15-minute intervals after a successful inference, if evidence and resources are available. One bounded inference job at a time. A slow or failed model leaves the deterministic system available.
6. After actual regular-session open and the first eligible completed stock bars, look for SPY/QQQ Moomoo order books. The live-receipt table refreshes every two seconds while visible. No option price is produced when no observed book exists. A pre-open order-book result is not proof of regular-session updates, and a recently received callback is not proof of an exchange-fresh quote.

OpenD failures, SDK absence, missing model, malformed model replies and denied subscriptions are explicit states. The two-pass local agent may choose at most three allowlisted Python evidence topics and generate a conditional narrative; it has no order, arbitrary network, filesystem or execution tools. All model narration is unverified interpretation. It cannot update canonical probabilities, economics or the PASS decision. A local inference success validates connectivity and structured output only, not the accuracy of market reasoning.

## OPRA future activation

The existing R21/R25 supervised Alpaca stream, discovery, immutable ledger and quote reconciliation remain available. The R26 launcher intentionally does not enable them. Alpaca indicative is not OPRA. If existing OPRA entitlement and permitted data rights are obtained later, configure the explicit options stream and discovery as documented by the R21/R25 modules. Provide API credentials only in local environment variables (never chat). Set the feed explicitly to opra, then verify actual timestamped events and matching contract identity/quote quality. Simply having credentials or an installed stream does not verify entitlement, freshness or independent authentication. An optional read-only SPY snapshot probe (explicit feed=opra, bounded to five records) is available only when AMEIVA_OPRA_PREFLIGHT_APPROVED=1 and the existing-rights and collection flags, explicit OPRA stream and credentials are present. The launcher turns this off. The test distinguishes an HTTP denial, a returned but non-fresh sample, and a recent provider-reported sample; no sample is independently authenticated. No paid calls are made by the R26 launcher.

The canonical options economics bridge remains blocked until the original decision packet has externally provided attestations, matching timestamped OPRA ledger data, verified underlying and matured historical price/IV analogs and product metadata. Moomoo receipt timestamps do not satisfy those gates. Historical pricing, calibration, independent forecast performance and execution readiness are still unproven.

## Tests

`python -m unittest discover -s tests -v` and `python scripts/check_ameiva_ui.py`. Tests use simulated model and provider replies; actual local OpenD and Ollama acceptance depends on the user's PC. No tests place orders or purchase a feed.
