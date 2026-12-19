"""Descriptive chart analysis from actual vendor OHLCV, not synthesized scanner candles."""
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo
import math
import statistics
from ameiva_integrity import session_class, session_bounds

ET = ZoneInfo("America/New_York")
CHART_SYMBOLS = ("SPY", "QQQ", "SMH", "AMD", "NVDA", "MU", "TSLA", "AVGO", "CRWV", "IREN", "INTC", "SNDK")
STEP = timedelta(minutes=5)


def timestamp(value):
    t = value if isinstance(value, datetime) else datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if t.utcoffset() is None:
        raise ValueError("aware timestamp required")
    return t.astimezone(timezone.utc)


def normalize(frame, at):
    """Keep only completed five-minute bars wholly inside the actual XNYS session."""
    at = timestamp(at)
    day = at.astimezone(ET).date()
    bounds = session_bounds(day)
    if bounds is None:
        return []
    opened, closed = bounds
    out = []
    seen = set()
    for idx, row in frame.iterrows():
        start = timestamp(idx)
        end = start + STEP
        if start.astimezone(ET).date() != day:
            continue
        if start < opened or end > closed:
            continue
        local = start.astimezone(ET)
        if local.minute % 5 or local.second or local.microsecond:
            raise ValueError("unaligned bar")
        if end > at:
            continue
        if start in seen:
            raise ValueError("duplicate bar")
        seen.add(start)
        o, h, l, c, v = [float(row[k]) for k in ("Open", "High", "Low", "Close", "Volume")]
        if not all(math.isfinite(x) for x in (o, h, l, c, v)) or not (0 < l <= min(o, c) <= max(o, c) <= h and v >= 0):
            raise ValueError("invalid OHLCV")
        out.append(dict(start_at=start.isoformat(), end_at=end.isoformat(),
                        open=o, high=h, low=l, close=c, volume=v))
    return sorted(out, key=lambda r: r["start_at"])


def analyze(bars, at):
    """Require a contiguous regular-session prefix; after-hours charts are context, not live signals."""
    at = timestamp(at)
    now_session = session_class(at, 0)
    base = {
        "status": "PASS", "bars": bars, "execution_authorized": False,
        "signal_eligible": False, "session_state": now_session,
        "source": "Yahoo five-minute OHLCV; delivery unverified",
    }
    if not bars:
        return dict(base, reason="no current session bars")
    starts = [timestamp(b["start_at"]) for b in bars]
    ends = [timestamp(b["end_at"]) for b in bars]
    for i, b in enumerate(bars):
        o, h, l, c, v = [float(b[k]) for k in ("open", "high", "low", "close", "volume")]
        if not all(math.isfinite(x) for x in (o, h, l, c, v)) or not (0 < l <= min(o, c) <= max(o, c) <= h and v >= 0):
            return dict(base, reason="invalid OHLCV")
        if ends[i] - starts[i] != STEP or ends[i] > at:
            return dict(base, reason="unfinished or malformed bar")
        if session_class(starts[i], STEP.total_seconds()) != "REGULAR":
            return dict(base, reason="bar outside regular session")
    if len(set(starts)) != len(starts):
        return dict(base, reason="duplicate bars")
    day = starts[0].astimezone(ET).date()
    bounds = session_bounds(day)
    if bounds is None:
        return dict(base, reason="no XNYS session for chart date")
    opened, closed = bounds
    if starts[0] != opened or day != at.astimezone(ET).date():
        return dict(base, reason="incomplete session prefix")
    if any(b - a != STEP for a, b in zip(starts, starts[1:])):
        return dict(base, reason="incomplete session prefix")
    if any(e > closed for e in ends):
        return dict(base, reason="cross-session bars")
    age = (at - ends[-1]).total_seconds()
    if age > 420:
        return dict(base, reason="stale completed bars", age_seconds=round(age))
    if len(bars) < 3:
        return dict(base, reason="opening range incomplete")
    closes = [b["close"] for b in bars]
    high = max(b["high"] for b in bars[:3])
    low = min(b["low"] for b in bars[:3])
    vol = sum(b["volume"] for b in bars)
    vwap = sum((b["high"] + b["low"] + b["close"]) / 3 * b["volume"] for b in bars) / vol if vol > 0 else None
    tr = [max(b["high"] - b["low"], abs(b["high"] - prev), abs(b["low"] - prev))
          for b, prev in zip(bars[1:], closes)]
    atr = statistics.mean(tr[-14:]) if len(tr) >= 14 else None
    mom = lambda n: 100 * (closes[-1] / closes[-1 - n] - 1) if len(closes) > n else None
    prior_vol = [b["volume"] for b in bars[-21:-1]]
    prior_mean = statistics.mean(prior_vol) if len(prior_vol) >= 5 else 0
    rv = bars[-1]["volume"] / prior_mean if prior_mean > 0 else None
    last = closes[-1]
    if vwap is None:
        structure = "NO_VOLUME"
    elif last > high and last > vwap:
        structure = "ABOVE_RANGE_AND_VWAP"
    elif last < low and last < vwap:
        structure = "BELOW_RANGE_AND_VWAP"
    elif last > vwap:
        structure = "ABOVE_VWAP"
    elif last < vwap:
        structure = "BELOW_VWAP"
    else:
        structure = "AT_VWAP"
    signal_eligible = now_session == "REGULAR"
    return dict(
        base, status="DESCRIPTIVE", age_seconds=round(age),
        last_completed_at=ends[-1].isoformat(), session_open_at=opened.isoformat(),
        session_close_at=closed.isoformat(), regular_session_active=signal_eligible,
        signal_eligible=signal_eligible, spot=last, opening_high=high, opening_low=low,
        vwap_est=vwap, atr14_5m=atr, momentum_5m_pct=mom(1),
        momentum_15m_pct=mom(3), momentum_60m_pct=mom(12),
        recent_volume_ratio=rv, structure=structure,
        session_high=max(b["high"] for b in bars),
        session_low=min(b["low"] for b in bars),
        forecast_calibrated=False,
        limitations=[
            "VWAP approximated from OHLCV.",
            "Volume ratio is trailing-bar, not time-of-day adjusted.",
            "Chart bars are vendor observations; delivery is not independently authenticated.",
            "After-hours and closed-session charts are context only, not current regular-session signals.",
        ],
    )


def capture(ticker, at=None):
    frame = ticker.history(period="1d", interval="5m", prepost=False, auto_adjust=False, timeout=10)
    received = datetime.now(timezone.utc) if at is None else timestamp(at)
    return analyze(normalize(frame, received), received)
