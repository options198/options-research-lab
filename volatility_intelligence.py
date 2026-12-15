"""Next-session total variance research challenger. No contract or live authority.

Input: one complete XNYS session per row, total RV = overnight squared log
return plus regular-session squared intraday log returns, unannualized.
close_return is adjusted close-to-close log return. Upstream must independently
verify bar completeness, corporate actions, provenance and license. A boolean
assertion here is not independent verification.
"""
from datetime import datetime, timedelta
import math
import numpy as np
from scipy.optimize import minimize
from session_clock import EquitySessionClock
from event_forecast import stamp as parse_iso

def stamp(value):
    t = parse_iso(value) if isinstance(value, str) else value
    if not isinstance(t, datetime) or t.utcoffset() is None:
        raise ValueError("timezone-aware timestamp required")
    return t

BASIS="OVERNIGHT_PLUS_REGULAR_SESSION_RV_V1"
ARMS=("LAST_RV","MEAN22","EWMA_RV","LOG_HAR","GARCH11")
MIN_HISTORY=100
FLOOR=1e-12

def _number(x):
    if isinstance(x,bool):
        raise ValueError("boolean is not a numeric observation")
    v=float(x)
    if not math.isfinite(v):
        raise ValueError("nonfinite observation")
    return v

def _panel(rows, clock):
    rows=list(rows)
    if not rows:
        raise ValueError("empty panel")
    symbol=rows[0]["symbol"]; source=rows[0]["source_id"]
    if not symbol or not source:
        raise ValueError("missing series identity")
    rv=[]; returns=[]; dates=[]; available=[]; prev=None
    cal=clock.calendar
    for r in rows:
        d=r["session"]
        if (r["symbol"]!=symbol or r["source_id"]!=source or
            r.get("basis")!=BASIS or not r.get("fingerprint") or
            r.get("verified") is not True or r.get("rights_cleared") is not True or
            r.get("complete") is not True):
            raise ValueError("series identity, provenance, rights or completeness")
        if not isinstance(d,str) or not cal.is_session(d):
            raise ValueError("invalid session")
        if prev is not None and cal.next_session(prev).date().isoformat()!=d:
            raise ValueError("missing, repeated or unordered session")
        close=cal.session_close(d).to_pydatetime()
        a=stamp(r["available_at"])
        if a<close:
            raise ValueError("session data available before close")
        v=_number(r["rv"]); ret=_number(r["close_return"])
        if not FLOOR<=v<=4 or abs(ret)>2:
            raise ValueError("unsupported variance or return")
        rv.append(v); returns.append(ret); dates.append(d); available.append(a)
        prev=d
    return symbol,source,dates,available,np.array(rv),np.array(returns)

def _har(v):
    # Log-HAR adaptation; fixed ridge and training-only smearing correction.
    x=np.array([[v[i],v[i-4:i+1].mean(),v[i-21:i+1].mean()]
                for i in range(21,len(v)-1)])
    x=np.log(x); y=np.log(v[22:])
    center=x.mean(axis=0); scale=np.maximum(x.std(axis=0),1e-8)
    X=np.column_stack([np.ones(len(x)),(x-center)/scale])
    coef=np.linalg.solve(X.T@X+np.diag([0.,.01,.01,.01]),X.T@y)
    q=np.log([v[-1],v[-5:].mean(),v[-22:].mean()])
    prediction=float(np.r_[1.,(q-center)/scale]@coef)
    correction=float(np.mean(np.exp(y-X@coef)))
    return math.exp(prediction)*correction

def _garch(r):
    # Gaussian quasi-MLE, zero mean, fixed stationarity bound; no hidden fallback.
    scale=max(float(np.sqrt(np.mean(r*r))),1e-6)
    x=r/scale
    def path(p):
        omega,alpha,beta=p
        h=1.; loss=0.
        for z in x:
            loss+=math.log(h)+z*z/h
            h=omega+alpha*z*z+beta*h
        return loss/len(x),h
    fit=minimize(lambda p:path(p)[0], [.05,.08,.87], method="SLSQP",
        bounds=[(1e-6,10.),(0.,.995),(0.,.995)],
        constraints=[{"type":"ineq","fun":lambda p:.995-p[1]-p[2]}],
        options={"maxiter":300,"ftol":1e-9})
    if not fit.success or not np.isfinite(fit.x).all() or fit.x[1]+fit.x[2]>.99500001:
        return None
    return float(path(fit.x)[1]*scale*scale)

def forecast_variance(rows, decision_at, *, clock=None):
    clock=clock or EquitySessionClock()
    symbol,source,dates,available,v,r=_panel(rows,clock)
    t=stamp(decision_at); cal=clock.calendar
    target=cal.next_session(dates[-1])
    if not cal.session_close(dates[-1]).to_pydatetime()<=t<cal.session_open(target).to_pydatetime():
        raise ValueError("decision must follow last close and precede next open")
    if any(a>t for a in available):
        raise ValueError("unavailable session observation")
    base=dict(symbol=symbol,source_id=source,target_session=target.date().isoformat(),
              decision_at=t.isoformat(),basis=BASIS,n=len(v),live_authorized=False,
              promotion_authorized=False,calibrated=False)
    if len(v)<MIN_HISTORY:
        return dict(base,status="PASS",reason="warmup",forecasts={})
    ew=float(v[0])
    for z in v[1:]:
        ew=.94*ew+.06*float(z)
    values=dict(LAST_RV=float(v[-1]),MEAN22=float(v[-22:].mean()),
                EWMA_RV=ew,LOG_HAR=_har(v),GARCH11=_garch(r))
    # All arms must produce valid estimates for common-cohort comparison.
    if any(x is None or not math.isfinite(x) or not FLOOR<=x<=4 for x in values.values()):
        return dict(base,status="PASS",reason="invalid_arm",forecasts={})
    return dict(base,status="RESEARCH",forecasts=values)

def qlike(actual, forecast):
    a=_number(actual); f=_number(forecast)
    if a<=0 or f<=0:
        raise ValueError("positive variance required")
    ratio=a/f
    return ratio-math.log(ratio)-1

def walk_forward(rows, *, first_target, last_target, data_kind, clock=None):
    """Fixed arms; expanding-window forecasts, every planned target retained.

    Development diagnostics only. Caller must pre-register the interval and
    independently establish untouched status; no automatic holdout claim.
    """
    if data_kind not in ("SYNTHETIC","HISTORICAL_RECONSTRUCTION"):
        raise ValueError("unknown data kind")
    clock=clock or EquitySessionClock(); rows=list(rows)
    _,_,dates,available,v,_=_panel(rows,clock)
    if first_target not in dates or last_target not in dates:
        raise ValueError("missing planned boundary")
    start=dates.index(first_target); end=dates.index(last_target)
    if start<MIN_HISTORY or end<start:
        raise ValueError("invalid evaluation interval")
    records=[]
    for i in range(start,end+1):
        at=clock.calendar.session_close(dates[i-1]).to_pydatetime()+timedelta(minutes=30)
        if any(a>at for a in available[:i]):
            records.append(dict(session=dates[i],status="PASS",reason="late_history"))
            continue
        f=forecast_variance(rows[:i],at,clock=clock)
        if f["status"]!="RESEARCH":
            records.append(dict(session=dates[i],status="PASS",reason=f["reason"]))
            continue
        records.append(dict(session=dates[i],status="SCORED",forecast=f["forecasts"],
                            actual=float(v[i]),loss={k:qlike(v[i],x) for k,x in f["forecasts"].items()}))
    scored=[r for r in records if r["status"]=="SCORED"]
    complete=len(scored)==len(records)
    # No winner or aggregate comparison on a partially observed cohort.
    scores={k:float(np.mean([r["loss"][k] for r in scored])) for k in ARMS} if complete else {}
    return dict(status="RESEARCH" if complete else "INCOMPLETE",data_kind=data_kind,
                planned=len(records),scored=len(scored),mean_qlike=scores,records=records,
                independent_holdout_verified=False,promotion_authorized=False,live_authorized=False)
