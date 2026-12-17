"""Ameiva's auditable, multi-source research dossier and opposing-thesis inventory."""
import ameiva_lab
import hashlib
import json


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False, default=str).encode()).hexdigest()


def _quote_counts(contracts):
    counts = {}
    for row in contracts.get("rows", []):
        status = (row.get("quote_integrity") or {}).get("status", row.get("status", "UNASSESSED"))
        counts[status] = counts.get(status, 0) + 1
    return counts


def build(state):
    """Assemble only supplied evidence. Missing inputs remain explicit; no probability is inferred."""
    market = state.get("market") or {}
    tape = state.get("tape") or {}
    contracts = state.get("contracts") or {}
    research = state.get("research") or {}
    news = state.get("news") or {}
    history = state.get("historical_context") or {}
    stream = state.get("stream") or {}
    flow = state.get("flow") or {}
    validation = state.get("validation") or {}
    forecast_validation = state.get("forecast_validation") or {}
    at = state.get("asof")
    rows = market.get("rows", [])
    theses = {x.get("ticker"): x for x in tape.get("theses", []) if x.get("ticker")}
    chart_map = tape.get("charts", {})
    quote_counts = _quote_counts(contracts)
    packet_wrapper = research.get("decision_packet") or {}
    packet = packet_wrapper.get("result")
    packet_age = None
    if packet and packet.get("decision_at"):
        try:
            from datetime import datetime, timezone
            packet_age = (datetime.fromisoformat(str(at).replace("Z","+00:00")) -
                          datetime.fromisoformat(str(packet["decision_at"]).replace("Z","+00:00"))).total_seconds()
        except (ValueError,TypeError):
            packet_age = None
    label = ameiva_lab.packet_label(packet_wrapper,at)
    canonical_fresh = label == "CURRENT_PROSPECTIVE_RESEARCH"
    forecast_engine = research.get("catalyst_reasoning") or {}
    forecast_result = forecast_engine.get("result") or {}
    volatility = research.get("volatility") or {}

    headlines = []
    for symbol, item in (history.get("symbols") or {}).items():
        for headline in item.get("headlines", []):
            headlines.append(dict(headline, ticker=symbol))
    headlines.sort(key=lambda x: x.get("published_at", ""), reverse=True)

    regular_rows = [r for r in rows if r.get("fresh") and r.get("session_class") == "REGULAR"]
    chart_rows = {s: c for s, c in chart_map.items() if c.get("status") == "DESCRIPTIVE"}
    signal_charts = {s: c for s, c in chart_rows.items() if c.get("signal_eligible") is True}
    metadata_valid_quotes = quote_counts.get("REPORTED_METADATA_VALID_UNVERIFIED", 0)
    canonical_available = bool(packet and packet.get("horizons"))
    canonical_candidate_count = sum(
        1 for horizon in (packet.get("horizons", {}) or {}).values()
        for candidate in horizon.get("contracts", [])
        if candidate.get("passes_provisional_model_filters") is True
    ) if packet and canonical_fresh and not ameiva_lab.missing_evidence(packet) else 0
    history_available = history.get("status") == "DESCRIPTIVE_UNVERIFIED" and bool(history.get("symbols"))
    catalyst_available = bool(headlines or news.get("records"))
    catalyst_questions = forecast_result.get("questions") or (packet or {}).get("questions", {})
    catalyst_package_ready = all(catalyst_questions.get(k, {}).get("status") == "METADATA_ACCEPTED"
                                 for k in ("event", "expectations", "outlook", "priced_in"))
    analogs_ready = (catalyst_questions.get("analogs", {}).get("status") == "RESEARCH_ONLY")
    volatility_available = (volatility.get("status") == "RAN_RESEARCH_ONLY" and
                            (volatility.get("result") or {}).get("status") not in ("PASS", "MISSING"))
    stream_available = bool(stream.get("quotes") or stream.get("feeds"))
    validation_count = int(validation.get("registered", 0) or 0)

    blockers = []
    if not regular_rows:
        blockers.append("No fresh regular-session scanner bars are available.")
    if not signal_charts:
        blockers.append("No fresh, contiguous, signal-eligible regular-session five-minute chart is available.")
    if not catalyst_available:
        blockers.append("No reported catalyst or filing metadata is available in the current local snapshot.")
    if not catalyst_package_ready:
        blockers.append("No complete point-in-time event, expectation, outlook and priced-in evidence package is available.")
    if not history_available:
        blockers.append("No descriptive historical context is available.")
    if not analogs_ready:
        blockers.append("No mature, embargoed historical analog distribution is available for the catalyst event.")
    if not volatility_available:
        blockers.append("No usable canonical volatility forecast is available.")
    if not metadata_valid_quotes:
        blockers.append("No option row passed quote metadata checks; missing provenance is not treated as a valid quote.")
    if not canonical_available:
        blockers.append("No canonical model decision packet is available.")
    elif packet.get("data_kind") != "PROSPECTIVE_RESEARCH":
        blockers.append("Simulation, historical or unknown evidence. Excluded from prospective research.")
    elif not canonical_fresh:
        blockers.append("The latest canonical packet is cached or stale; it is historical research context, not a current candidate.")
    if canonical_available and not canonical_candidate_count:
        blockers.append("A canonical packet exists, but no contract passed the provisional model and quote-integrity gates.")
    if not stream_available:
        blockers.append("No local streaming ledger observations are available.")
    if not validation_count:
        blockers.append("No prospective contract research cases have been frozen.")
    if not forecast_validation.get("registered", 0):
        blockers.append("No prospective forecast distributions have been frozen for benchmark comparison.")
    if not forecast_result:
        blockers.append("No canonical point-in-time forecast report is available.")

    hypotheses = []
    symbols = sorted(set(
        [r.get("ticker") for r in rows if r.get("ticker")] +
        [r.get("ticker") for r in contracts.get("rows", []) if r.get("ticker")] +
        list(theses.keys()) + list(chart_map.keys()) +
        list((history.get("symbols") or {}).keys())
    ))
    for symbol in symbols:
        market_row = next((r for r in rows if r.get("ticker") == symbol), None)
        thesis = theses.get(symbol, {})
        chart = chart_map.get(symbol, {})
        hist = (history.get("symbols") or {}).get(symbol, {})
        bull, bear, contradictions, unknowns = [], [], list(thesis.get("contradictions", [])), []
        if market_row and market_row.get("fresh") and market_row.get("session_class") == "REGULAR":
            change = market_row.get("change")
            if isinstance(change, (int, float)):
                (bull if change > 0 else bear if change < 0 else unknowns).append(
                    "Regular-session scanner daily change " + str(change) + "%."
                )
        else:
            unknowns.append("No fresh regular-session market observation.")
        relative = thesis.get("relative_daily_pp")
        if isinstance(relative, (int, float)):
            if relative > 0:
                bull.append("Outperformed the aligned sector/market benchmark by " + str(round(relative, 3)) + " percentage points.")
            elif relative < 0:
                bear.append("Underperformed the aligned sector/market benchmark by " + str(round(relative, 3)) + " percentage points.")
        else:
            unknowns.append("No aligned benchmark observation.")
        if chart.get("signal_eligible") is True:
            structure = chart.get("structure")
            if structure in ("ABOVE_RANGE_AND_VWAP", "ABOVE_VWAP"):
                bull.append("Regular-session chart structure is above estimated VWAP.")
            elif structure in ("BELOW_RANGE_AND_VWAP", "BELOW_VWAP"):
                bear.append("Regular-session chart structure is below estimated VWAP.")
            else:
                unknowns.append("Chart structure is not directionally classified.")
        else:
            unknowns.append("Chart is not eligible as a current regular-session signal.")
        if hist.get("returns_pct"):
            unknowns.append("Historical returns are descriptive context, not a calibrated forecast.")
        if headlines:
            related = [h for h in headlines if h.get("ticker") == symbol]
            if related:
                unknowns.append(str(len(related)) + " reported headline(s) require point-in-time expectation and source verification.")
        if not bull:
            bull.append("No current regular-session bullish evidence passed the local gates.")
        if not bear:
            bear.append("No current regular-session bearish evidence passed the local gates.")
        if not unknowns:
            unknowns.append("Forecast probabilities and profitability remain unvalidated.")
        hypotheses.append({
            "symbol": symbol,
            "observed_screen": thesis.get("screen"),
            "bull_case_evidence": bull,
            "bear_case_evidence": bear,
            "contradictions": sorted(set(contradictions)),
            "uncertainties": unknowns,
            "probabilities": None,
            "decision": "PASS",
        })

    next_actions = []
    if not regular_rows:
        next_actions.append("Wait for a fresh regular-session scanner capture; retain extended-hours data as a separate context stream.")
    if not signal_charts:
        next_actions.append("Capture a contiguous XNYS-session five-minute chart and align it with the benchmark bar.")
    if not catalyst_available:
        next_actions.append("Add timestamped catalyst records and pre-publication expectation vintages with source fingerprints.")
    if not history_available:
        next_actions.append("Refresh historical context and preserve the capture timestamp and vendor limitations.")
    if not metadata_valid_quotes:
        next_actions.append("Supply per-contract OCC identity, exchange quote time, capture time, bid/ask sizes, source ID, fingerprint, multiplier and deliverable attestations.")
    if not canonical_available:
        next_actions.append("Build a fresh PROSPECTIVE_RESEARCH evidence bundle from verified market, history, catalyst, volatility and option-chain inputs.")
    elif not canonical_fresh:
        next_actions.append("Refresh the point-in-time evidence bundle and regenerate the canonical packet before treating any candidate as current research.")
    if canonical_available and not canonical_candidate_count:
        next_actions.append("Inspect rejected contracts and missing quote provenance; do not weaken the quote-integrity or stress-EV gates.")
    if not stream_available:
        next_actions.append("If an existing entitled feed is already configured, start the read-only stream and inspect its continuity; do not purchase a new feed automatically.")
    if not validation_count:
        next_actions.append("Freeze eligible forecasts and contract hypotheses before their target timestamps, then resolve outcomes from timestamped observations.")

    source_inventory = {
        "market": {"status": market.get("status", "MISSING"), "source": market.get("source"),
                   "observations": len(rows), "fresh_regular": len(regular_rows),
                   "current_session": market.get("current_session")},
        "charts": {"status": "DESCRIPTIVE_VENDOR_DATA" if chart_rows else "MISSING_OR_STALE",
                   "symbols": len(chart_rows), "signal_eligible": len(signal_charts),
                   "source": "Yahoo five-minute OHLCV; delivery unverified"},
        "catalysts": {"status": "METADATA_ACCEPTED_NOT_AUTHENTICATED" if catalyst_package_ready else ("UNVERIFIED_METADATA" if catalyst_available else "MISSING"),
                      "headlines": len(headlines), "sec_records": len(news.get("records", [])),
                      "required_point_in_time_package_ready": catalyst_package_ready,
                      "limitations": "Headline publication metadata and SEC acceptance do not independently establish market dissemination or consensus surprise."},
        "history": {"status": history.get("status", "MISSING"), "symbols": len(history.get("symbols", {})),
                    "captured_at": history.get("captured_at"),"mature_analogs_available":analogs_ready},
        "volatility": {"status": volatility.get("status", "MISSING"),
                       "engine_status": (volatility.get("result") or {}).get("status")},
        "options": {"status": contracts.get("status", "MISSING"),
                    "raw_observations": len(contracts.get("rows", [])),
                    "quote_status_counts": quote_counts,
                    "report_written_at": contracts.get("report_written_at")},
        "stream": {"status": stream.get("status", "MISSING_STREAM"),
                   "feeds": len(stream.get("feeds", [])), "quotes": len(stream.get("quotes", [])),
                   "independent_verification": False},
        "flow": {"status": flow.get("status", "MISSING_FLOW"),
                 "rows": len(flow.get("rows", [])),
                 "institutional_identity_verified": False},
        "canonical_model": {"status": ((label if label!="CACHED_STALE_RESEARCH" else "CACHED_STALE_RESEARCH_PACKET") if not canonical_fresh else ("AVAILABLE_RESEARCH_ONLY" if canonical_candidate_count else "NO_ELIGIBLE_CONTRACTS")) if canonical_available else "MISSING",
                            "candidate_count": canonical_candidate_count,
                            "age_seconds": packet_age,
                            "data_kind": packet.get("data_kind") if packet else None,
                            "decision": "PASS"},
        "prospective_validation": {"contract_status": validation.get("status", "MISSING"),
                                   "contract_registered": validation_count,
                                   "contract_resolved": validation.get("resolved", 0),
                                   "forecast_status": forecast_validation.get("status", "MISSING"),
                                   "forecast_registered": forecast_validation.get("registered", 0),
                                   "forecast_resolved": forecast_validation.get("resolved", 0),
                                   "forecast_models": forecast_validation.get("models", {}),
                                   "forecast_common_sample_count": forecast_validation.get("common_sample_count", 0),
                                   "paired_comparisons_vs_unconditional": forecast_validation.get("paired_comparisons_vs_unconditional", {}),
                                   "actual_fills": False},
    }
    audit_input = {
        "asof": at, "source_inventory": source_inventory, "blockers": blockers,
        "hypotheses": hypotheses,
        "canonical_reasoning_sha256": forecast_result.get("input_sha256") or (packet or {}).get("input_sha256"),
        "canonical_packet_sha256": packet.get("reasoning_sha256") if packet else None,
    }
    return {
        "schema": "AMEIVA_RESEARCH_DOSSIER_R1",
        "asof": at,
        "status": "RESEARCH_DOSSIER_INCOMPLETE" if blockers else "RESEARCH_DOSSIER_ASSEMBLED",
        "decision": "PASS",
        "source_inventory": source_inventory,
        "hypothesis_review": hypotheses,
        "blockers": blockers,
        "next_research_actions": next_actions,
        "canonical_packet": packet,
        "audit": {"sha256": _digest(audit_input), "input_sha256": forecast_result.get("input_sha256") or (packet or {}).get("input_sha256"),
                  "packet_sha256": packet.get("reasoning_sha256") if packet else None},
        "limitations": [
            "This dossier organizes supplied local evidence; it does not authenticate a vendor or public source.",
            "No price-based causal attribution, calibrated probability, positive expected edge or profitability claim is made.",
            "Bull and bear evidence lists are an explicit countercase inventory, not investment recommendations.",
            "All decisions remain PASS; no order or paper-fill authorization is created.",
        ],
    }
