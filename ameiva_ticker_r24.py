"""Read-only US ticker chart and exploratory quantitative research.

Vendor OHLCV is not a live exchange quote. This module never emits alerts,
fills, contract recommendations, calibrated forecasts or execution permission.
"""
from collections import OrderedDict
from copy import deepcopy
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo
from math import isfinite, sqrt
from re import fullmatch
from statistics import mean, stdev
from threading import BoundedSemaphore, Lock
from time import monotonic

ET = ZoneInfo("America/New_York")
FRAMES = {"24H": ("2d", "5m", 300), "EXT": ("5d", "5m", 300), "1D": ("5d", "5m", 300), "5D": ("5d", "15m", 900),
          "1M": ("1mo", "30m", 1800), "3M": ("3mo", "1d", 0),
          "1Y": ("1y", "1d", 0)}


def validate(symbol, frame):
    if not isinstance(symbol, str) or not fullmatch(r"[A-Z][A-Z0-9.-]{0,9}", symbol):
        raise ValueError("Enter a US stock or ETF ticker (e.g., SPY, BRK-B).")
    if frame not in FRAMES:
        raise ValueError("Unsupported chart timeframe.")
    return symbol, frame


def vendor_history(symbol, period, interval):
    import yfinance as yf
    return yf.Ticker(symbol).history(period=period, interval=interval,
                                     auto_adjust=False, prepost=False, timeout=10)


def extended_vendor_history(symbol, period, interval):
    import yfinance as yf
    return yf.Ticker(symbol).history(period=period, interval=interval,
                                     auto_adjust=False, prepost=True, timeout=10)


def phase(at, bounds):
    """Calendar reference, not a promise of tradability at a specific venue."""
    day = at.astimezone(ET).date()
    session = bounds(day)
    if not session:
        return "CLOSED"
    lo = datetime.combine(day,time(4),ET)
    hi = datetime.combine(day,time(20),ET)
    if session[0] <= at < session[1]:
        return "REGULAR"
    if lo <= at < session[0]:
        return "PREMARKET"
    if session[1] <= at < hi:
        return "AFTER_HOURS"
    return "OVERNIGHT_UNSUPPORTED"


def cache_bucket(frame, at, bounds):
    """Invalidate across bar completions and calendar phase changes, even inside TTL."""
    seconds = FRAMES[frame][2]
    return (at.astimezone(ET).date().isoformat(), phase(at,bounds),
            int(at.timestamp()) // seconds if seconds else None)


def normalize(history, frame, at, bounds=None):
    """Completed valid bars only; extended observations never mix into daily research."""
    if at.utcoffset() is None:
        raise ValueError("Normalization timestamp must be timezone-aware.")
    at = at.astimezone(timezone.utc)
    if bounds is None:
        from ameiva_integrity import session_bounds
        bounds = session_bounds
    _, _, seconds = FRAMES[frame]
    seen, conflicts = {}, set()
    for stamp, row in history.iterrows():
        try:
            t = stamp.to_pydatetime() if hasattr(stamp, "to_pydatetime") else stamp
            if seconds:
                if t.utcoffset() is None:
                    continue
                start = t.astimezone(timezone.utc)
                session = bounds(start.astimezone(ET).date())
                end = start + timedelta(seconds=seconds)
                if not session:
                    continue
                kind = phase(start,bounds)
                # No 20:00–04:00 data is claimed. Require complete bars wholly
                # inside a permitted phase; do not bridge regular boundaries.
                if start.second or start.microsecond or start.timestamp() % seconds:
                    continue
                if frame == "EXT":
                    local_day = start.astimezone(ET).date()
                    limits = {"PREMARKET": (datetime.combine(local_day,time(4),ET),session[0]),
                              "REGULAR": session,
                              "AFTER_HOURS": (session[1],datetime.combine(local_day,time(20),ET))}
                    if kind not in limits or not limits[kind][0] <= start < end <= limits[kind][1]:
                        continue
                elif not session[0] <= start < end <= session[1]:
                    continue
            else:
                day = t.astimezone(ET).date() if t.utcoffset() is not None else t.date()
                session = bounds(day)
                if not session:
                    continue
                start, end = session
                kind = "REGULAR"
            if end > at:
                continue
            o, h, l, c, v = (float(row[k]) for k in ("Open", "High", "Low", "Close", "Volume"))
            if not all(isfinite(x) for x in (o, h, l, c, v)) or not 0 < l <= min(o, c) <= max(o, c) <= h or v < 0:
                continue
            key = start.isoformat()
            bar = dict(at=key, end_at=end.isoformat(), session=start.astimezone(ET).date().isoformat(),
                       open=o, high=h, low=l, close=c, volume=v, phase=kind)
            if key in seen and seen[key] != bar:
                conflicts.add(key)
            seen[key] = bar
        except (ValueError, TypeError, KeyError, AttributeError, OverflowError):
            continue
    bars = [seen[k] for k in sorted(seen) if k not in conflicts]
    if frame == "1D" and bars:
        day = bars[-1]["session"]
        bars = [b for b in bars if b["session"] == day]
    if frame == "EXT":
        days = sorted({b["session"] for b in bars})[-2:]
        bars = [b for b in bars if b["session"] in days]
    return bars[-600:]


def change(a, b):
    return 100 * (b / a - 1)


def quantile(xs, q):
    vals = sorted(xs)
    i = (len(vals) - 1) * q
    lo = int(i)
    return vals[lo] + (i - lo) * (vals[min(lo + 1, len(vals) - 1)] - vals[lo])


def evidence(bars, benchmark):
    """Descriptive daily measures; forward analogs never include the current outcome."""
    if not bars:
        return {"status": "DAILY_HISTORY_UNAVAILABLE", "bull": [], "bear": [], "analogs": []}
    closes = [b["close"] for b in bars]
    n = len(closes)
    last = closes[-1]
    returns = {str(h): change(closes[-1-h], last) for h in (1,5,20,60,252) if n > h}
    sma = {str(h): mean(closes[-h:]) for h in (20,50) if n >= h}
    vol = [change(a,b) for a,b in zip(closes, closes[1:])]
    atr = [max(b["high"]-b["low"], abs(b["high"]-a["close"]), abs(b["low"]-a["close"]))
           for a,b in zip(bars,bars[1:])]
    bull, bear = [], []
    for h,v in sma.items():
        (bull if last > v else bear).append(f"Last completed daily close {'above' if last > v else 'at or below'} its {h}-session average.")
    for h in ("5","20"):
        if h in returns and returns[h] != 0:
            (bull if returns[h] > 0 else bear).append(f"{h}-session close return: {returns[h]:+.2f}%.")
    peer = {b["session"]: b["close"] for b in benchmark}
    common = [(b["close"],peer[b["session"]]) for b in bars if b["session"] in peer]
    rel = None
    if len(common) >= 21 and bars[-1]["session"] in peer:
        a,b = common[-21],common[-1]
        rel = change(a[0],b[0]) - change(a[1],b[1])
        if rel != 0:
            (bull if rel > 0 else bear).append(f"20 matched-session relative return vs SPY: {rel:+.2f} percentage points.")
    analogs = []
    if n >= 20:
        regime = last > mean(closes[-20:])
        for horizon in (1,5):
            # Window endpoints are separated by the forecast horizon, to avoid
            # overlapping forward returns. Features use only data available at i.
            sample = [change(closes[i], closes[i+horizon])
                      for i in range(19,n-horizon,horizon)
                      if (closes[i] > mean(closes[i-19:i+1])) == regime]
            item = {"sessions": horizon, "count": len(sample), "condition": "above 20-day average" if regime else "at/below 20-day average"}
            if len(sample) >= 20:
                item.update({"p10":quantile(sample,.1), "median":quantile(sample,.5), "p90":quantile(sample,.9)})
            analogs.append(item)
    recent = bars[-20:]
    return {"status":"DESCRIPTIVE_ONLY","last_session":bars[-1]["session"],"daily_bars":n,
            "close":last,"returns_pct":returns,"sma":sma,"realized_vol_20_pct":stdev(vol[-20:])*sqrt(252) if len(vol)>=20 else None,
            "atr_14":mean(atr[-14:]) if len(atr)>=14 else None,
            "range_low_20":min(b["low"] for b in recent) if n>=20 else None,
            "range_high_20":max(b["high"] for b in recent) if n>=20 else None,
            "relative_20_pp":rel,"volume_vs_prior20":bars[-1]["volume"]/mean(b["volume"] for b in bars[-21:-1]) if n>=21 and mean(b["volume"] for b in bars[-21:-1])>0 else None,
            "bull":bull,"bear":bear,"analogs":analogs,
            "limitations":"Unadjusted vendor closes; splits/distributions can distort returns. Session gaps, survivorship and sample selection are not independently audited. Analog quantiles are descriptive, not calibrated predictions."}


class TickerService:
    def __init__(self, history=vendor_history, extended_history=extended_vendor_history, bounds=None, extended=None, research_root=None):
        if bounds is None:
            from ameiva_integrity import session_bounds
            bounds = session_bounds
        self.research_root = research_root
        self.history = history
        self.extended = extended
        self.extended_history = extended_history
        self.bounds = bounds
        self.cache = OrderedDict()
        self.lock = Lock()
        self.slots = BoundedSemaphore(2)

    def chart(self, symbol, frame, at):
        validate(symbol, frame)
        if at.utcoffset() is None:
            raise ValueError("Chart timestamp must be timezone-aware.")
        at = at.astimezone(timezone.utc)
        if self.research_root is not None and frame in ("1Y","3M"):
            from astronaut_research_cache import cached_chart
            local=cached_chart(self.research_root,symbol,frame,at)
            if local:return local
        if frame=="24H":
            with self.lock:
                if self.extended is None:
                    from ameiva_overnight_r25 import OvernightService
                    self.extended=OvernightService()
            return deepcopy(self.extended.chart(symbol,at))
        key = symbol, frame
        bucket = cache_bucket(frame,at,self.bounds)
        now = monotonic()
        ttl = 60 if frame in ("EXT","1D","5D") else 300
        with self.lock:
            cached = self.cache.get(key)
            if cached and now - cached[0] < (ttl if cached[1]["bars"] else 15) and cached[1]["captured_at"] <= at.isoformat() and cached[2] == bucket:
                self.cache.move_to_end(key)
                return deepcopy(cached[1])
        period, interval, _ = FRAMES[frame]
        out = {"symbol":symbol, "frame":frame,"interval":interval,"source":"Yahoo Finance via yfinance",
               "captured_at":at.isoformat(),"bars":[],"status":"VENDOR_UNAVAILABLE","exchange_realtime_verified":False,
               "current_phase":bucket[1],"scope":"EXTENDED_CONTEXT_ONLY" if frame=="EXT" else "REGULAR_SESSION_ONLY",
               "overnight_20_to_04_supported":False}
        try:
            provider = self.extended_history if frame == "EXT" else self.history
            out["bars"] = normalize(provider(symbol,period,interval),frame,at,self.bounds)
            out["status"] = "COMPLETED_VENDOR_BARS" if out["bars"] else "NO_COMPLETED_VENDOR_BARS"
        except Exception:
            pass
        with self.lock:
            # A slower concurrent older request cannot overwrite newer evidence.
            previous = self.cache.get(key)
            if not previous or previous[1]["captured_at"] <= at.isoformat():
                self.cache[key] = (now,deepcopy(out),bucket)
                self.cache.move_to_end(key)
            while len(self.cache) > 64:
                self.cache.popitem(last=False)
        return out

    def research(self, symbol, frame, at=None):
        validate(symbol,frame)
        at = at or datetime.now(timezone.utc)
        if at.utcoffset() is None:
            raise ValueError("Research timestamp must be timezone-aware.")
        at = at.astimezone(timezone.utc)
        if not self.slots.acquire(blocking=False):
            return {"symbol":symbol,"frame":frame,"status":"BUSY","decision":"PASS","execution_authorized":False}
        try:
            selected = self.chart(symbol,frame,at)
            daily = selected if frame == "1Y" else self.chart(symbol,"1Y",at)
            bench = daily if symbol == "SPY" else self.chart("SPY","1Y",at)
            session_context=None
            if frame=="24H":
                from ameiva_session_prep_r25 import row,last_completed_session
                session_context=row(symbol,selected,daily,at,last_completed_session(at))
            return {"symbol":symbol,"frame":frame,"status":selected["status"],"chart":selected,"session_context":session_context,
                    "daily":evidence(daily["bars"],bench["bars"]),
                    "decision":"PASS","execution_authorized":False}
        finally:
            self.slots.release()


def compact_research(result):
    chart=result.get("chart",{})
    bars=chart.get("bars",[])
    return {"symbol":result.get("symbol"),"status":result.get("status"),"last_bar":bars[-1] if bars else None,
            "source":chart.get("source"),"captured_at":chart.get("captured_at"),"current_phase":chart.get("current_phase"),
            "scope":chart.get("scope"),"overnight_20_to_04_supported":chart.get("overnight_20_to_04_supported",False),"daily":result.get("daily",{}),"session_context":result.get("session_context"),"frame":result.get("frame"),
            "execution_authorized":False,"decision":"PASS"}


def packet_summary(wrapped, at):
    """Read-only presentation of the canonical packet, never a new ranking."""
    from ameiva_packet_freshness_r27 import classify
    p = wrapped.get("result") if isinstance(wrapped,dict) else None
    if not isinstance(p,dict) or not p.get("symbol"):
        return None
    freshness=classify(wrapped,at)
    horizons = {}
    raw_horizons=p.get("horizons")
    if not freshness["display_evidence"] or not isinstance(raw_horizons,dict):
        raw_horizons={}
    for h, item in raw_horizons.items():
        if not isinstance(item,dict):continue
        contracts = []
        raw_contracts=item.get("contracts")
        for c in (raw_contracts[:12] if isinstance(raw_contracts,list) else []):
            if not isinstance(c,dict):continue
            fields = ("contract_id","side","strike","expires_at","modeled_net_ev","joint_stress_ev",
                      "full_premium_and_fees_at_risk","positive_scenario_weight","scenario_count","matched_days",
                      "p10_return","p50_return","p90_return","rejection_reasons","passes_cross_model_review")
            contracts.append({k:c.get(k) for k in fields})
        horizons[h] = {"status":item.get("status"),"model_review":item.get("model_review"),
                       "target_at":item.get("target_at"),"forecast_status":item.get("forecast_status"),"contracts":contracts}
    discrepancy=None
    if freshness["display_evidence"]:
        try:
            candidate=p.get("stock_intelligence",{}).get("expectation_discrepancy",{}).get("result",{})
            if isinstance(candidate,dict) and candidate.get("status")=="DESCRIPTIVE_CATALYST":discrepancy=candidate
        except AttributeError:pass
    return {"symbol":p["symbol"],"decision_at":p.get("decision_at"),"data_kind":p.get("data_kind"),"discrepancy":discrepancy,
            "cached":bool(wrapped.get("cached")),"freshness":freshness,"blockers":p.get("blockers",[]),"horizons":horizons,
            "limitations":p.get("limitations",[]),"decision":"PASS","execution_authorized":False}

