"""Calendar-bound preparation from already collected vendor context, no trade signals."""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

ET=ZoneInfo("America/New_York")

def stamp(value):
    t=value if isinstance(value,datetime) else datetime.fromisoformat(str(value).replace("Z","+00:00"))
    if t.utcoffset() is None:
        raise ValueError("aware timestamp required")
    return t.astimezone(timezone.utc)

def session_window(at,bounds):
    at=stamp(at)
    day=at.astimezone(ET).date()
    previous=upcoming=None
    for i in range(15):
        session=bounds(day-timedelta(days=i))
        if session and session[1]<=at:
            previous=session
            break
    for i in range(15):
        session=bounds(day+timedelta(days=i))
        if session and session[1]>at:
            upcoming=session
            break
    return previous,upcoming

def build(at, context, headlines, bounds=None):
    if bounds is None:
        from ameiva_integrity import session_bounds
        bounds=session_bounds
    at=stamp(at)
    previous,upcoming=session_window(at,bounds)
    result={"status":"CALENDAR_UNAVAILABLE","asof":at.isoformat(),"previous_close":None,
            "session_open":None,"session_close":None,"context_captured_at":None,"context_age_seconds":None,
            "coverage_status":"UNAVAILABLE","headline_count":0,"headlines":[],"decision":"PASS",
            "execution_authorized":False,"worldwide_coverage_verified":False,
            "limitations":["Only existing US ticker-associated vendor headlines; title-level attribution, not verified event impact.",
                           "No worldwide newswire, point-in-time consensus, overnight quote entitlement or completeness guarantee.",
                           "An empty list means no matching observations were collected; not absence of news."]}
    if not previous or not upcoming:
        return result
    close=stamp(previous[1])
    opened,closed=map(stamp,upcoming)
    result.update(status="CURRENT_SESSION_CONTEXT" if opened<=at<closed else "NEXT_SESSION_PREP",
                  previous_close=close.isoformat(),session_open=opened.isoformat(),session_close=closed.isoformat())
    try:
        captured=stamp(context["captured_at"])
        age=(at-captured).total_seconds()
        if age<0:raise ValueError("future context")
        result.update(context_captured_at=captured.isoformat(),context_age_seconds=round(age),
                      coverage_status="STALE_VENDOR_CONTEXT" if age>1800 else "RECENT_VENDOR_CONTEXT_UNVERIFIED")
    except (ValueError,TypeError,KeyError,AttributeError):
        return result
    # Headlines must have been published between previous actual close and the
    # immutable context receipt. A later wall clock cannot make future data valid.
    found={}
    for row in headlines:
        try:
            pub=stamp(row["published_at"])
            title=row["title"].strip()
            if not title or not close<=pub<=captured or row.get("status")!="UNVERIFIED_VENDOR_HEADLINE":
                continue
            key=" ".join(title.casefold().split())
            if key not in found or pub<stamp(found[key]["published_at"]):
                found[key]={k:row.get(k) for k in ("title","published_at","publisher","url","category","symbols","status")}
        except (ValueError,TypeError,KeyError,AttributeError):
            continue
    ordered=sorted(found.values(),key=lambda row:stamp(row["published_at"]),reverse=True)
    result.update(headline_count=len(ordered),headlines=ordered[:30])
    return result
