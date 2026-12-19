"""R4 frozen probability calibration and matched prospective diagnostics.
Research only. No forecast promotion and no inference from retrospective trader claims.
"""
from collections import defaultdict
from functools import lru_cache
from datetime import timedelta
from math import log
from statistics import mean
from zoneinfo import ZoneInfo
from event_forecast import stamp, number
from noesis_reasoning import fingerprint

ET=ZoneInfo("America/New_York")

def probability(x):
    p=number(x)
    if not 0<=p<=1:raise ValueError("probability outside [0,1]")
    return p

def identity(r):
    keys=("model_id","horizon_basis","horizon_minutes","target_definition")
    if not all(r.get(k) for k in keys):raise ValueError("missing forecast identity")
    if type(r["horizon_minutes"]) is not int or r["horizon_minutes"]<=0:raise ValueError("horizon")
    return tuple(r[k] for k in keys)

@lru_cache(maxsize=1)
def research_clock():
    from session_clock import EquitySessionClock
    return EquitySessionClock()

def row_times(r):
    d,f,t=map(stamp,(r["decision_at"],r["frozen_at"],r["target_at"]))
    if not d<=f<t or r.get("data_kind")!="PROSPECTIVE_RESEARCH" or not r.get("forecast_fingerprint"):
        raise ValueError("not a frozen prospective forecast")
    from ameiva_integrity import session_class
    if session_class(d.isoformat())!="REGULAR":raise ValueError("decision outside regular session")
    clock=research_clock()
    if r.get("horizon_basis")!=clock.basis or clock.end(d,r["horizon_minutes"])!=t:
        raise ValueError("forecast target does not match trading-minute horizon")
    return d,f,t

def label(r):
    o=r["outcome"]
    if not o.get("source_id") or not o.get("fingerprint") or o.get("verified") is not True or type(o.get("up")) is not bool:
        raise ValueError("invalid label metadata")
    t=stamp(r["target_at"]); obs,avail=map(stamp,(o["observed_at"],o["available_at"]))
    if obs!=t or avail<obs:raise ValueError("label chronology")
    return int(o["up"]),avail

def fit(rows, *, cutoff, model_identity, bins=5, min_days=20):
    """Day-balanced fixed-bin reliability mapping with a one-day embargo.
    Missing/immature rows are counted, not silently recoded as failures.
    """
    at=stamp(cutoff); mature_before=at-timedelta(days=1)
    if type(bins) is not int or not 2<=bins<=10 or type(min_days) is not int or min_days<20:
        raise ValueError("configuration")
    groups=[defaultdict(list) for _ in range(bins)]
    allids=set(); used=[]; skipped=0
    for r in rows:
        if identity(r)!=tuple(model_identity):raise ValueError("mixed calibration cohort")
        if not r.get("id") or r["id"] in allids:raise ValueError("duplicate forecast")
        allids.add(r["id"])
        d,f,t=row_times(r)
        p=probability(r["p"])
        if f>=mature_before or t>=mature_before or r.get("outcome") is None:
            skipped+=1;continue
        if stamp(r["outcome"]["available_at"])>=mature_before:skipped+=1;continue
        y,_=label(r)
        groups[min(bins-1,int(p*bins))][d.astimezone(ET).date().isoformat()].append(y)
        used.append(r["id"])
    rates=[]
    for g in groups:
        rates.append((sum(mean(v) for v in g.values())+1)/(len(g)+2) if len(g)>=min_days else None)
    model=dict(schema="AMEIVA_CALIBRATION_R4",fit_cutoff=at.isoformat(),identity=list(model_identity),
               bins=bins,min_distinct_days=min_days,days_per_bin=[len(g) for g in groups],
               rates=rates,fit_ids=sorted(used),skipped=skipped,independent_validation=False)
    return dict(model,model_sha256=fingerprint(model))

def apply(model,r):
    if fingerprint({k:v for k,v in model.items() if k!="model_sha256"})!=model.get("model_sha256"):
        raise ValueError("calibration model digest mismatch")
    d,_,_=row_times(r)
    if identity(r)!=tuple(model["identity"]) or d<stamp(model["fit_cutoff"]) or r["id"] in model["fit_ids"]:
        raise ValueError("not a matched out-of-fit forecast")
    p=probability(r["p"])
    return model["rates"][min(model["bins"]-1,int(p*model["bins"]))]

def evaluate(model,rows,*,expected_ids,observed_by):
    """Compare raw and calibrated probabilities on a frozen complete cohort.
    Unmapped bins abstain; missing outcomes remain visible; no optimization.
    """
    rows=list(rows);ids=list(expected_ids)
    if len(ids)!=len(set(ids)) or len(rows)!=len(ids) or {r["id"] for r in rows}!=set(ids):
        raise ValueError("scheduled cohort mismatch")
    cutoff=stamp(observed_by);days=defaultdict(list);missing=abstain=0
    for r in rows:
        _,f,_=row_times(r)
        if f>cutoff:raise ValueError("forecast frozen after evaluation cutoff")
        p=probability(r["p"]);q=apply(model,r)
        if r.get("outcome") is None or stamp(r["outcome"]["available_at"])>cutoff:
            missing+=1;continue
        y,_=label(r)
        if q is None:abstain+=1;continue
        def ll(x):
            x=max(1e-6,min(1-1e-6,x))
            return -(y*log(x)+(1-y)*log(1-x))
        day=stamp(r["decision_at"]).astimezone(ET).date().isoformat()
        days[day].append(((p-y)**2,(q-y)**2,ll(p),ll(q)))
    # Report paired descriptive metrics, never call them independent validation.
    scores=[tuple(mean(x[i] for x in vals) for i in range(4)) for vals in days.values()]
    metrics=dict(zip(("raw_brier","mapped_brier","raw_log_loss","mapped_log_loss"),
                     (mean(x[i] for x in scores) for i in range(4)))) if scores else None
    return dict(status="DESCRIPTIVE_COMPLETE" if not missing and not abstain and len(days)>=30 else "INCOMPLETE_OR_INSUFFICIENT",
                scheduled=len(ids),missing=missing,unmapped=abstain,matched_days=len(days),
                paired_day_balanced_metrics=metrics,decision="PASS",independent_validation=False,live_authorized=False)
