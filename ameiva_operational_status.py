"""Operational evidence coverage, separate from forecast quality or authorization."""
from collections import Counter

def build(market, contracts, tape, research, forecast_validation, *, bundle_present, worker):
    market_rows = market.get("rows", [])
    option_rows = contracts.get("rows", [])
    charts = tape.get("charts", {})
    missing, invalid = Counter(), Counter()
    for row in option_rows:
        integrity = row.get("quote_integrity") or {}
        missing.update(set(integrity.get("missing_fields") or []))
        invalid.update(set(integrity.get("invalid_fields") or []))
    chart_rows = []
    for ticker, chart in sorted(charts.items()):
        bars = chart.get("bars") or []
        chart_rows.append({
            "ticker": ticker, "bars_present": len(bars),
            "last_bar_end_at": bars[-1].get("end_at") if bars else None,
            "signal_eligible": chart.get("signal_eligible") is True,
            "session": chart.get("session_state"),
            "reason": chart.get("reason"),
            "status": chart.get("status"),
        })
    packet = research.get("decision_packet") or {}
    return {
        "session": (market.get("current_session") or {}).get("state"),
        "scanner": {"observations": len(market_rows),
                    "fresh_regular": market.get("fresh_regular_count", 0),
                    "raw_row_count": market.get("raw_row_count"),
                    "rejected_row_count": market.get("rejected_row_count"),
                    "file_written_at": market.get("file_written_at"),
                    "status": market.get("status"),
                    "reason_counts": dict(Counter(r.get("freshness_status", "UNKNOWN") for r in market_rows))},
        "options": {"observations": len(option_rows),
                    "metadata_valid": contracts.get("quote_metadata_valid_count", 0),
                    "report_age_seconds": contracts.get("report_age_seconds"),
                    "report_status": contracts.get("status"),
                    "missing_field_counts": dict(missing),
                    "invalid_field_counts": dict(invalid),
                    "independently_authenticated": False},
        "charts": {"symbols_with_bars": sum(r["bars_present"] > 0 for r in chart_rows),
                   "signal_eligible": sum(r["signal_eligible"] for r in chart_rows),
                   "symbols": chart_rows},
        "evidence": {"bundle_present": bool(bundle_present),
                     "packet_cached": bool(packet.get("cached")),
                     "packet_present": bool(packet.get("result"))},
        "validation": {"registered_forecasts": forecast_validation.get("registered", 0),
                       "worker_active": worker.get("active") is True,
                       "last_error": worker.get("last_error")},
        "decision": "PASS", "execution_authorized": False,
    }
