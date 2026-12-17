"""Desk-only supplemental scanner observations. Never mix sources in canonical forecasts."""
from collections import Counter
from math import isfinite,isclose
from ameiva_integrity import stamp,session_class

def finite(x):return isinstance(x,(int,float)) and not isinstance(x,bool) and isfinite(x)

def fresh(row,at):
    try:return row.get("fresh") is True and row.get("session_class")=="REGULAR" and session_class(at)=="REGULAR" and 0<=(stamp(at)-stamp(row["bar_end_at"])).total_seconds()<=120
    except (ValueError,TypeError,KeyError):return False

def enrich(desk,managed,at):
    rows=managed.get("rows",[]);counts=Counter(r.get("ticker") for r in rows)
    added=filled=0
    for r in rows:
        s=r.get("ticker")
        if not s or counts[s]!=1 or not fresh(r,at):continue
        item=desk["symbols"].setdefault(s,{"news":[],"contracts":[]})
        m=item.get("market")
        if not m or not fresh(m,at):
            item["market"]=dict(r,desk_source="managed scanner; supplemental only")
            # No benchmark/thesis from a different snapshot.
            item["relative"]=None;item["thesis"]=None;item["countercase"]=None
            added+=1;continue
        if any(m.get(k) is not None for k in ("gap_pct","intraday_pct")):continue
        try:
            if stamp(m["bar_end_at"])!=stamp(r["bar_end_at"]):continue
            if not all(finite(v) for v in (m["price"],r["price"],m["change"],r["change"],r["gap_pct"],r["intraday_pct"])):continue
            if not isclose(m["price"],r["price"],rel_tol=1e-6) or not isclose(m["change"],r["change"],abs_tol=.0001):continue
            if not isclose((1+r["gap_pct"]/100)*(1+r["intraday_pct"]/100),1+r["change"]/100,rel_tol=1e-7):continue
            item["market"]=dict(m,gap_pct=r["gap_pct"],intraday_pct=r["intraday_pct"],gap_source="matched managed scanner bar")
            filled+=1
        except (ValueError,TypeError,KeyError):continue
    desk["supplemental_scanner"]={"rows_added_or_refreshed":added,"matched_gap_fields_filled":filled,"canonical_inputs_changed":False}
    return desk
