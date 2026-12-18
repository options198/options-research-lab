"""Ameiva market-session and option-quote integrity gates.

This module validates reported observations; it never authenticates a vendor feed or
authorizes execution. XNYS is used as a regular-session reference calendar.
"""
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from zoneinfo import ZoneInfo
import math
import re
import exchange_calendars as xc

ET = ZoneInfo("America/New_York")
UTC = timezone.utc
MAX_QUOTE_AGE_SECONDS = 5
MAX_CAPTURE_LAG_SECONDS = 5
MAX_SPREAD_PCT = 12.0


def stamp(value):
    if isinstance(value, datetime):
        result = value
    else:
        result = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if result.utcoffset() is None:
        raise ValueError("timezone-aware timestamp required")
    return result.astimezone(UTC)


@lru_cache(maxsize=1)
def calendar():
    return xc.get_calendar("XNYS")


@lru_cache(maxsize=1024)
def session_bounds(day):
    label = day.isoformat() if isinstance(day, date) else str(day)[:10]
    cal = calendar()
    if not cal.is_session(label):
        return None
    return cal.session_open(label).to_pydatetime(), cal.session_close(label).to_pydatetime()


def session_class(value, duration_seconds=0):
    """Classify a timestamp/interval against the actual XNYS session, including early closes."""
    start = stamp(value)
    duration = float(duration_seconds)
    if not math.isfinite(duration) or duration < 0 or duration > 86400:
        raise ValueError("invalid observation duration")
    local_day = start.astimezone(ET).date()
    bounds = session_bounds(local_day)
    if bounds is None:
        return "CLOSED"
    opened, closed = bounds
    end = start + timedelta(seconds=duration)
    if opened <= start < closed and end <= closed:
        return "REGULAR"
    if end <= opened:
        return "PREMARKET"
    if start >= closed:
        return "AFTER_HOURS"
    return "CROSSES_SESSION_BOUNDARY"


def current_session(value):
    at = stamp(value)
    state = session_class(at, 0)
    bounds = session_bounds(at.astimezone(ET).date())
    return {
        "state": state,
        "asof": at.isoformat(),
        "timezone": "America/New_York",
        "calendar": "XNYS",
        "session_open_at": bounds[0].isoformat() if bounds else None,
        "session_close_at": bounds[1].isoformat() if bounds else None,
    }


def market_bar_integrity(bar_at, asof, *, interval_seconds=60, max_age_seconds=120):
    """Bar_Time_CT is treated as bar-start time, matching the legacy 60s close adjustment."""
    at = stamp(asof)
    start = stamp(bar_at)
    end = start + timedelta(seconds=interval_seconds)
    age = (at - end).total_seconds()
    bar_session = session_class(start, interval_seconds)
    current = session_class(at, 0)
    if age < 0:
        status = "FUTURE_OBSERVATION"
    elif bar_session != "REGULAR":
        status = bar_session
    elif current != "REGULAR":
        status = "SESSION_NOT_OPEN"
    elif age > max_age_seconds:
        status = "STALE"
    else:
        status = "FRESH_REGULAR"
    bounds = session_bounds(start.astimezone(ET).date())
    return {
        "status": status,
        "fresh": status == "FRESH_REGULAR",
        "bar_session": bar_session,
        "current_session": current,
        "bar_start_at": start.isoformat(),
        "bar_end_at": end.isoformat(),
        "age_seconds": round(age, 3),
        "session_open_at": bounds[0].isoformat() if bounds else None,
        "session_close_at": bounds[1].isoformat() if bounds else None,
        "calendar": "XNYS",
        "interval_seconds": interval_seconds,
    }


def _first(row, *keys):
    for key in keys:
        value = row.get(key)
        if value not in (None, ""):
            return value
    return None


def _boolean(value):
    if value is True:
        return True
    if isinstance(value, str):
        return value.strip().lower() in ("true", "1", "yes")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return value == 1
    return False


def _number(value, name):
    if isinstance(value, bool):
        raise ValueError("invalid " + name)
    result = float(value)
    if not math.isfinite(result):
        raise ValueError("invalid " + name)
    return result


def _occ_identity(contract_id):
    match = re.fullmatch(r"\s*([A-Z0-9. ]{1,6})\s*(\d{6})([CP])(\d{8})\s*", str(contract_id).upper())
    if not match:
        return None
    root, ymd, side, strike = match.groups()
    year = 2000 + int(ymd[:2])
    try:
        expiry = date(year, int(ymd[2:4]), int(ymd[4:6]))
    except ValueError:
        return None
    return {"underlying": re.sub(r"[\s.]", "", root.upper()), "expiry": expiry, "side": side, "strike": int(strike) / 1000.0}


def option_quote_integrity(row, asof, *, max_age_seconds=MAX_QUOTE_AGE_SECONDS,
                           max_capture_lag_seconds=MAX_CAPTURE_LAG_SECONDS,
                           max_spread_pct=MAX_SPREAD_PCT):
    """Check one option row. Metadata validity is not independent feed authentication."""
    at = stamp(asof)
    missing = []
    invalid = []
    contract_id = _first(row, "contract_id", "occ_symbol", "option_symbol", "id", "contract")
    underlying = _first(row, "underlying", "ticker")
    expiry_value = _first(row, "expiry", "expiration", "expires_at")
    side_value = _first(row, "side", "right")
    strike_value = _first(row, "strike")
    quote_value = _first(row, "quote_at", "quote_time", "exchange_at", "timestamp")
    captured_value = _first(row, "captured_at", "received_at", "received")
    source_id = _first(row, "source_id", "source", "feed")
    fingerprint = _first(row, "fingerprint")
    bid_value = _first(row, "bid", "bp")
    ask_value = _first(row, "ask", "ap")
    bid_size_value = _first(row, "bid_size", "bs")
    ask_size_value = _first(row, "ask_size", "as")
    multiplier_value = _first(row, "multiplier", "contract_multiplier")

    required = {
        "contract_id": contract_id, "underlying": underlying, "expiry": expiry_value,
        "side": side_value, "strike": strike_value, "quote_at": quote_value,
        "captured_at": captured_value, "source_id": source_id, "fingerprint": fingerprint,
        "bid": bid_value, "ask": ask_value, "bid_size": bid_size_value,
        "ask_size": ask_size_value, "multiplier": multiplier_value,
    }
    missing.extend(name for name, value in required.items() if value in (None, ""))
    for key in ("quote_verified", "rights_cleared", "standard_deliverable"):
        if not _boolean(row.get(key)):
            missing.append(key + "_attestation")

    result = {
        "status": "MISSING_PROVENANCE",
        "metadata_valid": False,
        "independently_authenticated": False,
        "execution_authorized": False,
        "missing_fields": sorted(set(missing)),
        "invalid_fields": [],
        "quote_age_seconds": None,
        "capture_lag_seconds": None,
        "spread_pct": None,
        "session_class": None,
        "contract_id": str(contract_id) if contract_id is not None else None,
        "source_id": str(source_id) if source_id is not None else None,
    }

    quote_at = captured_at = expiry = None
    bid = ask = bid_size = ask_size = strike = multiplier = None
    side = None
    if quote_value not in (None, ""):
        try:
            quote_at = stamp(quote_value)
        except (ValueError, TypeError, OverflowError):
            invalid.append("invalid_quote_timestamp")
    if captured_value not in (None, ""):
        try:
            captured_at = stamp(captured_value)
        except (ValueError, TypeError, OverflowError):
            invalid.append("invalid_capture_timestamp")
    if expiry_value not in (None, ""):
        try:
            expiry = date.fromisoformat(str(expiry_value)[:10])
        except (ValueError, TypeError):
            invalid.append("invalid_expiry")
    if side_value not in (None, ""):
        side_text = str(side_value).upper()
        side = "C" if side_text in ("C", "CALL") else "P" if side_text in ("P", "PUT") else side_text
        if side not in ("C", "P"):
            invalid.append("invalid_option_side")

    for value, name in ((bid_value, "bid"), (ask_value, "ask"),
                        (bid_size_value, "bid_size"), (ask_size_value, "ask_size"),
                        (strike_value, "strike"), (multiplier_value, "multiplier")):
        if value in (None, ""):
            continue
        try:
            parsed = _number(value, name)
            if name == "bid": bid = parsed
            elif name == "ask": ask = parsed
            elif name == "bid_size": bid_size = parsed
            elif name == "ask_size": ask_size = parsed
            elif name == "strike": strike = parsed
            elif name == "multiplier": multiplier = parsed
        except (ValueError, TypeError, OverflowError):
            invalid.append("invalid_" + name)

    if bid is not None and ask is not None:
        if not (0 < bid <= ask):
            invalid.append("invalid_bid_ask")
        if bid + ask > 0:
            spread_pct = 100.0 * (ask - bid) / ((ask + bid) / 2.0)
            result["spread_pct"] = round(spread_pct, 4) if math.isfinite(spread_pct) else None
            if not math.isfinite(spread_pct) or spread_pct < 0:
                invalid.append("invalid_spread")
            elif spread_pct > max_spread_pct:
                invalid.append("spread_above_limit")
    if bid_size is not None and bid_size < 1:
        invalid.append("insufficient_bid_size")
    if ask_size is not None and ask_size < 1:
        invalid.append("insufficient_ask_size")
    if strike is not None and strike <= 0:
        invalid.append("invalid_strike")
    if multiplier is not None and multiplier != 100:
        invalid.append("unsupported_multiplier")

    if contract_id not in (None, ""):
        occ = _occ_identity(contract_id)
        if occ is None:
            invalid.append("contract_id_not_standard_OCC")
        else:
            if underlying not in (None, "") and occ["underlying"] != re.sub(r"[\s.]", "", str(underlying).upper()):
                invalid.append("underlying_contract_id_mismatch")
            if expiry is not None and occ["expiry"] != expiry:
                invalid.append("expiry_contract_id_mismatch")
            if side is not None and occ["side"] != side:
                invalid.append("side_contract_id_mismatch")
            if strike is not None and not math.isclose(occ["strike"], strike, abs_tol=0.0005):
                invalid.append("strike_contract_id_mismatch")

    if quote_at is not None:
        age = (at - quote_at).total_seconds()
        result["quote_age_seconds"] = round(age, 3)
        if not 0 <= age <= max_age_seconds:
            invalid.append("stale_or_future_quote")
        quote_session = session_class(quote_at, 0)
        result["session_class"] = quote_session
        if quote_session != "REGULAR" or session_class(at, 0) != "REGULAR":
            invalid.append("outside_regular_option_session")
        if expiry is not None and expiry <= quote_at.date():
            invalid.append("expired_contract")
    if quote_at is not None and captured_at is not None:
        lag = (captured_at - quote_at).total_seconds()
        result["capture_lag_seconds"] = round(lag, 3)
        if not 0 <= lag <= max_capture_lag_seconds or captured_at > at:
            invalid.append("invalid_capture_chronology")

    result["invalid_fields"] = sorted(set(invalid))
    result["metadata_valid"] = not result["missing_fields"] and not result["invalid_fields"]
    result["status"] = "REPORTED_METADATA_VALID_UNVERIFIED" if result["metadata_valid"] else (
        "INVALID_QUOTE_METADATA" if result["invalid_fields"] else "MISSING_PROVENANCE"
    )
    return result
