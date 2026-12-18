"""Canonical descriptive scanner snapshot. No quote authentication or execution."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
from hashlib import sha256
import json
from math import isfinite
from copy import deepcopy

CORE=("SPY","QQQ","IWM","TSLA","NVDA","MU")

def aware(value):
    t=value if isinstance(value,datetime) else datetime.fromisoformat(value.replace("Z","+00:00"))
    if t.utcoffset() is None:raise ValueError("aware time required")
    return t.astimezone(timezone.utc)

def finite(value):
    return isinstance(value,(int,float)) and not isinstance(value,bool) and isfinite(value)

def canonicalize(market, asof):
    """Fail closed on ambiguous symbols; preserve aged observations, never label them live.
    ID covers exact selected source and observations, not the changing request clock.
    """
    at=aware(asof); out=deepcopy(market)
    rows=out.get("rows",[])
    counts=Counter(r.get("ticker") for r in rows)
    kept=[]; quarantined=[]
    for row in rows:
        sym=row.get("ticker")
        try:
            if not isinstance(sym,str) or not sym or counts[sym]!=1:raise ValueError("duplicate or missing identity")
            if not finite(row.get("price")) or row["price"]<=0:raise ValueError("invalid price")
            end=aware(row["bar_end_at"])
            if end>at:raise ValueError("future bar")
            row["bar_end_at"]=end.isoformat()
            row["fresh"]=bool(row.get("fresh") is True and row.get("session_class")=="REGULAR" and 0<=(at-end).total_seconds()<=120)
            if not row["fresh"]:row["signal"]="PASS_STALE_OR_NONREGULAR"
            kept.append(row)
        except (ValueError,TypeError,KeyError,AttributeError,OverflowError) as exc:
            quarantined.append({"ticker":sym,"reason":str(exc)})
    kept.sort(key=lambda r:r["ticker"])
    # Keep the payload stable across consumers while age/freshness is separately assessed.
    payload={"schema":"ASTRONAUT_MARKET_OBSERVATIONS_V1","scanner_path":out.get("scanner_path"),
             "rows":[{k:v for k,v in r.items() if k not in {"age_seconds","fresh","current_session","freshness_status","signal"}} for r in kept],
             "quarantined":sorted(quarantined,key=lambda x:str(x["ticker"]))}
    digest=sha256(json.dumps(payload,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
    grouped=defaultdict(list)
    for r in kept:
        if r["fresh"] and r.get("sector") not in ("MARKET","MACRO") and finite(r.get("change")):
            grouped[r["bar_end_at"]].append(r)
    end=max(grouped, key=lambda k:(len(grouped[k]),k)) if grouped else None
    cohort=grouped[end] if end else []
    out.update(rows=kept,fresh_regular_count=sum(r["fresh"] for r in kept),quote_verified=False,
               snapshot_id=digest,snapshot_asof=at.isoformat(),snapshot_schema=payload["schema"],
               quarantine=quarantined,coverage={"core_expected":list(CORE),
               "core_recent":[s for s in CORE if any(r["ticker"]==s and r["fresh"] for r in kept)]},
               synchronized_breadth={"bar_end_at":end,"observed":len(cohort),
               "advancing":sum(r["change"]>0 for r in cohort),"declining":sum(r["change"]<0 for r in cohort),
               "unchanged":sum(r["change"]==0 for r in cohort),"scope":"selected scanner equities only; not exchange-wide",
               "independent_quote_verification":False},decision="PASS",execution_authorized=False)
    if not out["fresh_regular_count"] and out.get("status")=="REGULAR_SESSION_RECENT_BARS_UNVERIFIED":
        out["status"]="STALE_OR_MISSING"
    return out
