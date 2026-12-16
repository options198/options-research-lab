"""Fail-closed quote provenance checks; research classification only, never execution."""
from datetime import datetime, timezone
from math import isfinite

FEED_KINDS = {"OPRA_REALTIME", "OPRA_DELAYED", "INDICATIVE", "END_OF_DAY"}

def _time(value):
    if not isinstance(value, str):
        raise ValueError("timestamp must be an ISO-8601 string")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("invalid timestamp") from exc
    if parsed.utcoffset() is None:
        raise ValueError("timezone offset required")
    return parsed.astimezone(timezone.utc)

def classify_quote(record, decision_at, max_age_seconds=2.0):
    """Classify a quote snapshot; never establishes entitlement, fillability or execution."""
    if not isinstance(record, dict):
        raise ValueError("quote record must be an object")
    required = ("source_id", "contract_id", "feed_kind", "quote_at",
                "received_at", "captured_at", "bid", "ask", "bid_size", "ask_size")
    missing = [key for key in required if key not in record]
    if missing:
        raise ValueError("missing fields: " + ",".join(missing))
    if not all(isinstance(record[k], str) and record[k].strip()
               for k in ("source_id", "contract_id")):
        raise ValueError("source_id and contract_id must be non-empty")
    kind = record["feed_kind"]
    if kind not in FEED_KINDS:
        raise ValueError("unknown feed_kind")
    if isinstance(max_age_seconds, bool) or not isinstance(max_age_seconds, (int, float)) or not isfinite(max_age_seconds) or max_age_seconds < 0:
        raise ValueError("max_age_seconds must be finite and non-negative")
    decision = _time(decision_at)
    quote_at, received_at, captured_at = (
        _time(record[k]) for k in ("quote_at", "received_at", "captured_at"))
    if not quote_at <= received_at <= captured_at <= decision:
        raise ValueError("non-causal quote/receive/capture/decision ordering")
    values = (record["bid"], record["ask"], record["bid_size"], record["ask_size"])
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not isfinite(v) for v in values):
        raise ValueError("quote prices and sizes must be finite numbers")
    bid, ask, bid_size, ask_size = values
    if bid < 0 or ask <= 0 or bid > ask or bid_size < 0 or ask_size < 0:
        raise ValueError("invalid or crossed NBBO")
    age = (decision - quote_at).total_seconds()
    if kind == "OPRA_REALTIME" and age <= max_age_seconds and bid_size > 0 and ask_size > 0:
        status = "DECLARED_REALTIME_FRESH"
    elif kind == "OPRA_REALTIME" and age <= max_age_seconds:
        status = "MISSING_SIZE"
    elif kind == "OPRA_DELAYED":
        status = "DELAYED_CONTEXT"
    elif kind == "END_OF_DAY":
        status = "HISTORICAL_CONTEXT"
    elif kind == "INDICATIVE":
        status = "INDICATIVE_CONTEXT"
    else:
        status = "STALE_REALTIME"
    return {
        "status": status,
        "quote_age_seconds": age,
        "research_usable": status in {"DECLARED_REALTIME_FRESH", "DELAYED_CONTEXT",
                                      "HISTORICAL_CONTEXT", "INDICATIVE_CONTEXT"},
        "execution_eligible": False,
        "reason": "feed kind is caller-declared; entitlement, authenticity, venue state and fillability require independent verification",
    }
