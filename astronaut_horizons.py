"""Independent multi-horizon description. Never infer institutional ownership."""
from datetime import timedelta
from functools import lru_cache
from math import isfinite
from statistics import fmean, pstdev

from ameiva_integrity import ET, calendar, stamp


@lru_cache(maxsize=16)
def endpoints(day):
    # Only weeks whose last scheduled session is strictly before the NY cutoff.
    monday = day - timedelta(days=day.weekday())
    dates = calendar().sessions_in_range(monday - timedelta(weeks=32),
                                         monday + timedelta(days=6))
    ends = {}
    daily = []
    for d in dates:
        key = d.date().isoformat()
        ends[d.date().isocalendar()[:2]] = key
        if d.date() < day:
            daily.append(key)
    return daily[-20:], [x for x in ends.values() if x < day.isoformat()][-26:]


def levels(rows, at):
    out = dict(status="WAIT_HISTORY", positioning="UNAVAILABLE", decision="PASS",
               execution_authorized=False, probability=None, expected_value=None)
    try:
        day = stamp(at).astimezone(ET).date()
        daily, weekly = endpoints(day)
        if len(daily) != 20 or len(weekly) != 26:
            return out

        def close(key):
            x = rows[key]["close"]
            if isinstance(x, bool) or not isfinite(x) or x <= 0:
                raise ValueError("invalid close")
            return float(x)

        d, w = list(map(close, daily)), list(map(close, weekly))
        ema = fmean(w[:13])
        for x in w[13:]:
            ema += (x - ema) / 7
        sma = fmean(w[-20:])
        mid, width = fmean(d), 2 * pstdev(d)
        upper, lower = mid + width, mid - width
        if not all(map(isfinite, (upper, lower, ema, sma))):
            return out
        weekly_state = ("ABOVE_BOTH" if w[-1] > max(ema, sma) else
                        "BELOW_BOTH" if w[-1] < min(ema, sma) else "BETWEEN_OR_TOUCH")
        daily_state = ("FLAT" if not width else "UPPER" if d[-1] >= upper else
                       "LOWER" if d[-1] <= lower else "INSIDE")
        return dict(out, status="DESCRIPTIVE_UNVERIFIED", daily_end=daily[-1],
                    weekly_end=weekly[-1], weekly_close=w[-1], daily_close=d[-1],
                    ema13=ema, sma20=sma, upper=upper, lower=lower,
                    weekly_state=weekly_state, daily_state=daily_state)
    except (ValueError, KeyError, TypeError, OverflowError, IndexError, AttributeError):
        return out


def consistent(x):
    if not isinstance(x,dict):
        return False
    values = [x.get(k) for k in ("weekly_close","daily_close","ema13","sma20","upper","lower")]
    if any(type(v) not in (int,float) or not isfinite(v) for v in values):
        return False
    w,d,e,s,u,l = values
    if min(w,d,e,s,u)<=0 or u<l:
        return False
    week = "ABOVE_BOTH" if w>max(e,s) else "BELOW_BOTH" if w<min(e,s) else "BETWEEN_OR_TOUCH"
    day = "FLAT" if u==l else "UPPER" if d>=u else "LOWER" if d<=l else "INSIDE"
    return (week,day)==(x.get("weekly_state"),x.get("daily_state"))


def describe(context, asof, symbols):
    result = dict(status="WAIT_CONTEXT", rows=[], decision="PASS", execution_authorized=False)
    try:
        at = stamp(asof)
        if context.get("research_cache_status")=="OBSERVED_DAILY_CONTEXT":
            from astronaut_research_cache import expected
            end = expected(at)
            items = context.get("symbols",{})
            for sym in symbols or sorted(items):
                row = items.get(sym,{})
                h = row.get("horizon_levels")
                if (row.get("symbol")==sym and row.get("status")=="COMPLETED_SESSION_CONTEXT"
                        and end and end==row.get("last_session") and consistent(h)
                        and h.get("daily_end")==end and stamp(row["captured_at"])<=at
                        and h.get("weekly_end")==endpoints(stamp(end+"T17:00:00Z").date()+timedelta(days=1))[1][-1]):
                    result["rows"].append(dict(h,symbol=sym))
            if result["rows"]:
                return dict(result,status="DESCRIPTIVE_UNVERIFIED")
        captured = stamp(context["captured_at"])
        start = stamp(context["started_at"])
        if (context.get("status") != "DESCRIPTIVE_UNVERIFIED" or start > captured
                or not 0 <= (at - captured).total_seconds() <= 1800):
            return result
        daily, weekly = endpoints(at.astimezone(ET).date())
        items = context["symbols"]
        for sym in symbols or sorted(items):
            x = items.get(sym, {}).get("horizon_levels", {})
            if (consistent(x) and x.get("status") == "DESCRIPTIVE_UNVERIFIED" and
                    (x.get("daily_end"), x.get("weekly_end")) == (daily[-1], weekly[-1])):
                result["rows"].append(dict(x, symbol=sym))
        if result["rows"]:
            result["status"] = "DESCRIPTIVE_UNVERIFIED"
        return result
    except (KeyError, TypeError, ValueError, AttributeError, IndexError, OverflowError):
        return dict(result, rows=[])
