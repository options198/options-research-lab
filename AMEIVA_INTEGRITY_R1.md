# Ameiva Integrity & Reasoning Sprint R1

Release target: `0.5.0-founder-rc1`. This sprint upgrades the local research integrity pipeline. It does not add brokerage access, order placement, paid data subscriptions, or profitability claims.

## 1. Session-aware market observations

`ameiva_integrity.py` uses the XNYS exchange calendar and America/New_York session time to classify observations as:

- `PREMARKET`
- `REGULAR`
- `AFTER_HOURS`
- `CLOSED`
- `CROSSES_SESSION_BOUNDARY`

Scanner `Bar_Time_CT` values retain the existing contract that the timestamp is the bar start; the one-minute bar end is calculated before freshness is evaluated. A bar is marked fresh only when the bar interval is regular-session, the current time is regular-session, and the completed bar is within the configured age limit. A recent after-hours bar cannot become a regular-session signal.

Five-minute chart normalization uses the actual XNYS session open and close, including scheduled early closes. A closed-session chart can remain descriptive context, but `signal_eligible` is false.

The calendar is a US-equity regular-session reference. It is not a complete product-specific calendar for every ETF, index, futures contract, or international market.

## 2. Per-contract quote integrity

Each raw option row is assessed independently of its CSV file modification time. The integrity gate checks:

- Standard OCC contract identity against underlying, expiration, call/put side and strike.
- Exchange quote timestamp and local capture timestamp chronology.
- Quote age and capture lag.
- Positive, ordered bid/ask and displayed bid/ask size.
- Spread limit.
- Standard 100-share multiplier and explicit standard-deliverable, quote-verification and rights-cleared attestations.
- Regular-session timing.

A row that passes is labeled `REPORTED_METADATA_VALID_UNVERIFIED`. This means its supplied metadata is internally consistent. It does **not** mean the exchange, vendor, or timestamp has been independently authenticated. The gate never authorizes execution.

The canonical decision packet now preserves the contract identity and provenance fields needed for the prospective registration gate. Empirical contract research is assembled at 60, 390 and 780 regular trading-minute horizons when each horizon passes its own model and quote gates. Raw CSV rows that lack these fields remain visible as unverified observations; they are not promoted into canonical candidates.

## 3. Auditable research dossier

`ameiva_dossier.py` assembles one local dossier with:

- Market session and freshness inventory.
- Five-minute chart status and signal eligibility.
- Reported headlines and SEC filing context.
- Historical context and mature catalyst analog availability.
- Volatility research status.
- Per-contract quote-integrity counts.
- Streaming and flow status.
- Canonical model packet status.
- Prospective contract and forecast validation status.
- Explicit blockers, next research actions, and a SHA-256 audit digest.

The dossier does not fill missing evidence with assumptions. It distinguishes historical descriptive returns from mature event analogs, headlines from point-in-time expectations, and modeled contract candidates from raw option observations.

## 4. Deterministic adversarial reasoning

The default local Assistant now performs a bounded read-only workflow:

1. Select research routes from the question and requested symbols.
2. Gather current local market, chart, historical, catalyst, options, stream and integrity evidence.
3. Inventory bullish evidence.
4. Inventory bearish counterevidence.
5. Surface contradictions and missing evidence.
6. Preserve the system decision as `PASS`.

The local review is deterministic Python logic, not a hosted language model. The optional hosted agent remains opt-in and separately configured. Web retrieval requires explicit external-model consent and the local `AMEIVA_ENABLE_WEB=1` setting; no external API or data purchase is enabled by this sprint.

## 5. Prospective forecast freezing and benchmarks

A local background watcher checks for new `PROSPECTIVE_RESEARCH` bundles every second, so forecast freezing does not depend on the dashboard's 30-second refresh cycle. It processes the bundle only while its decision timestamp is fresh, then freezes the report before its target time. The canonical contract packet is appended to the content-addressed research journal and remains visible later as cached/stale research; it is never presented as a current quote. The immutable content-addressed record stores:

- The source-bundle digest and reasoning-report digest.
- Decision and target timestamps.
- Entry price only when the underlying snapshot has the required source, fingerprint, rights and quote-verification metadata and is fresh at decision time.
- Unconditional, price-only and catalyst distributions at each available horizon.
- Empirical analog paths and weights.

The validation report compares the three models on both their individual resolved samples and a common cohort using paired median absolute error, quantile pinball loss, direction accuracy, central-80% coverage, up/down Brier score and empirical CRPS.

If a local IEX/SIP stream is already configured, Ameiva can use a timestamped underlying bid/ask midpoint within five seconds before or after the target as a **hypothetical quote proxy**, selecting the nearest regular-session quote and retaining ambiguous/missing outcomes as unresolved. Missing or ambiguous outcomes remain unresolved. This is not a fill, does not establish independent source authentication, and cannot prove profitability. Small samples remain descriptive.

Contract research registration now requires the full per-contract quote metadata gate before a prospective contract case can be frozen.

## 6. Files and status

- `ameiva_integrity.py`: session classification and option quote metadata checks.
- `noesis_chart_intelligence.py`: XNYS-aware chart bars and signal gate.
- `noesis_tape_context.py`: exact same-bar regular-session benchmark alignment.
- `ameiva_dossier.py`: auditable multi-source dossier.
- `ameiva_adversarial.py`: deterministic countercase review.
- `ameiva_validation.py`: immutable forecast freezes, benchmark scoring and prospective contract tracking.
- `noesis_workspace.py`: local report integration and automatic fresh prospective forecast freeze.
- `noesis_workspace.html`: session, quote, dossier, reasoning and validation views.

Run the full regression suite with:

```text
python -m unittest discover -s tests -v
python scripts/check_ameiva_ui.py
```

All decisions remain `PASS`. No live orders, paper fills, personalized recommendations, independent profitability verification, or client access are authorized.
