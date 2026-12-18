# R27 — Existing-feed stability and local AI readiness

Start with the existing OpenD account signed in, Ollama running and the already installed qwen3:4b-instruct model. Stop the older Ameiva launcher normally before launching START_AMEIVA_PREOPEN.bat in the extracted R27 folder. No paid route or hosted model is enabled. The unchanged launcher defaults to SPY and QQQ research only.

Visit http://127.0.0.1:8766/api/readiness (use the actual launcher port if different). This compact read-only JSON reports the revision, stock coverage audit age, Moomoo subscription results, current book count, recent push receipt count, local inference test state and independent forecast evidence blockers. It does not expose keys. The overview and next-session views display the same distinctions rather than labeling configuration as inference.

The Moomoo worker uses actual contract identities from the provider directory. When permission allows, a recent, regular-session provider snapshot supplies the spot reference for coverage selection; otherwise an eligible scanner bar supplies it. No stale snapshot or invented contract qualifies. The worker holds a bounded five-minute connection, accepts partial subscription coverage, explicitly marks initial book polls as such, and does not promote prior-session/prior-connection records to recent callbacks. Recent push means recent *local receipt*, not verified exchange time. Segment size is bounded to 15 MB, low disk space below 1 GiB pauses capture, and no journals are deleted automatically. Local SDK/permissions and callback performance still require real Windows acceptance.

The local reasoning agent now forces the observed Moomoo and canonical quote-integrity topics into questions about options. Smaller planner and narrative budgets plus longer bounded timeouts accommodate slower local CPUs. The background brief changes scope during regular trading. Model output is interpretation, not validation; only empirical, independently verified inputs can establish contract economics.

Readiness must not be confused with verified OPRA data or out-of-sample forecasting accuracy. The R25 canonical bridge is unchanged, and remains blocked until externally attested timestamped options data and the underlying and matured historical analog evidence are available. The user has opted not to purchase a feed; R27 makes no OPRA request by default.

Tests use simulated providers and local inference replies; actual broker connection, timestamps, runtime speed and forecasting performance are not established by passing CI.
