"""Single chronology classification for read-only canonical research presentation."""
from datetime import datetime,timezone
from math import isfinite

MAX_RECENT_SECONDS=5

def aware(value):
    if not isinstance(value,(datetime,str)):
        raise ValueError("timestamp required")
    t=value if isinstance(value,datetime) else datetime.fromisoformat(value.replace("Z","+00:00"))
    if t.utcoffset() is None:
        raise ValueError("aware timestamp required")
    return t.astimezone(timezone.utc)

def classify(wrapped,at):
    p=wrapped.get("result") if isinstance(wrapped,dict) else None
    result={"status":"NO_PACKET","packet_age_seconds":None,"display_evidence":False,"recent":False}
    if not isinstance(p,dict) or not isinstance(p.get("symbol"),str) or not p["symbol"]:
        return result
    try:
        age=(aware(at)-aware(p.get("decision_at"))).total_seconds()
        if not isfinite(age):
            raise ValueError("nonfinite age")
    except (ValueError,TypeError,OverflowError):
        return dict(result,status="INVALID_PACKET_CHRONOLOGY")
    result["packet_age_seconds"]=age
    if age<0:
        return dict(result,status="FUTURE_PACKET_REJECTED")
    kind=p.get("data_kind")
    if kind in ("SYNTHETIC","HISTORICAL_RECONSTRUCTION"):
        return dict(result,status="HISTORICAL_OR_SYNTHETIC_RESEARCH",display_evidence=True)
    if kind!="PROSPECTIVE_RESEARCH":
        return dict(result,status="UNKNOWN_PACKET_KIND")
    if "cached" in wrapped and not isinstance(wrapped["cached"],bool):
        return dict(result,status="INVALID_CACHE_MARKER")
    if wrapped.get("cached") is True:
        return dict(result,status="CACHED_RESEARCH",display_evidence=True)
    if age>MAX_RECENT_SECONDS:
        return dict(result,status="STALE_RESEARCH",display_evidence=True)
    return dict(result,status="RECENT_PROSPECTIVE_UNVERIFIED",display_evidence=True,recent=True)
