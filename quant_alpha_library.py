"""Independent research primitives; not a trading or promotion interface.

All returns are decimals. Caller must independently authenticate data and rights.
No external social content, order routing, or live authorization.
"""
from datetime import datetime, timedelta
import math
import numpy as np
from scipy.linalg import solveh_banded
from scipy.optimize import minimize


def stamp(x):
    t = datetime.fromisoformat(x.replace("Z", "+00:00")) if isinstance(x, str) else x
    if not isinstance(t, datetime) or t.utcoffset() is None:
        raise ValueError("timezone-aware timestamp required")
    return t


def vector(x):
    a = np.asarray(x, dtype=float)
    if a.ndim != 1 or not len(a) or not np.isfinite(a).all():
        raise ValueError("finite nonempty vector required")
    return a


def causal_trend(bars, decision_at, *, window=60, penalty=1600., fast=5, slow=20):
    """Independent endpoint smoother on log closes; only completed known bars.

    Each bar: end_at, available_at, close. Missing-session checks upstream.
    Recompute each endpoint on its own trailing window, never revise old endpoints.
    """
    t = stamp(decision_at)
    if not (3 <= window <= 5000 and 1 <= fast < slow and
            math.isfinite(penalty) and 0 < penalty <= 1e10):
        raise ValueError("invalid trend configuration")
    bars = list(bars)
    times = [stamp(b["end_at"]) for b in bars]
    if any(a >= b for a,b in zip(times,times[1:])):
        raise ValueError("bar order/duplicate")
    if any(e > stamp(b["available_at"]) or stamp(b["available_at"]) > t
           for e,b in zip(times,bars)):
        raise ValueError("unfinished or unavailable bar")
    p = vector([b["close"] for b in bars])
    if np.any(p <= 0):
        raise ValueError("nonpositive close")
    if len(p) < window + slow - 1:
        return {"status":"PASS","reason":"trend_warmup"}
    # Banded positive-definite system for second-difference regularization.
    diag = np.full(window,6.); diag[:2]=[1.,5.]; diag[-2:]=[5.,1.]
    if window == 3:
        diag[1]=4.
    off = np.full(window-1,-4.); off[[0,-1]]=-2.
    band = np.zeros((3,window))
    band[0] = 1 + penalty*diag
    band[1,:-1] = penalty*off
    band[2,:-2] = penalty
    logp = np.log(p)
    endpoints = np.array([solveh_banded(band,logp[j-window:j],lower=True)[-1]
                          for j in range(len(p)-slow+1,len(p)+1)])
    return {"status":"RESEARCH","trend_log":float(endpoints[-1]),
            "trend_spread":float(endpoints[-fast:].mean()-endpoints.mean()),
            "residual":float(logp[-1]-endpoints[-1]),"live_authorized":False}


def analog_distribution(history, query, *, min_sessions=40, max_distance=2.,
                        embargo_seconds=0):
    """Robust scaled nearest-neighbor joint return/IV distribution.

    Rows: session_id, feature_at, available_at, label_at, label_available_at,
    features (ordered), return, iv_change. Query: decision_at, feature_at,
    available_at, features. One row per independent session; same horizon and
    feature schema must be enforced by caller. No automatic data entitlement.
    """
    t=stamp(query["decision_at"])
    if not stamp(query["feature_at"]) <= stamp(query["available_at"]) <= t:
        raise ValueError("query feature not known")
    if min_sessions < 10 or not math.isfinite(max_distance) or max_distance <= 0 or embargo_seconds < 0:
        raise ValueError("invalid analog configuration")
    q=vector(query["features"]); known=[]; seen=set()
    cutoff=t-timedelta(seconds=embargo_seconds)
    for r in history:
        f,a,l,b=map(stamp,(r["feature_at"],r["available_at"],r["label_at"],r["label_available_at"]))
        if not f<=a<l<=b:
            raise ValueError("invalid training chronology")
        if b>=cutoff:
            continue
        sid=r["session_id"]
        if not sid or sid in seen:
            raise ValueError("duplicate session")
        seen.add(sid)
        x=vector(r["features"])
        y=vector([r["return"],r["iv_change"]])
        if x.shape!=q.shape:
            raise ValueError("feature dimension mismatch")
        known.append((sid,x,y))
    if len(known)<min_sessions:
        return {"status":"PASS","reason":"insufficient_mature_sessions","n":len(known)}
    known.sort(key=lambda r:r[0])
    X=np.stack([r[1] for r in known]); Y=np.stack([r[2] for r in known])
    center=np.median(X,axis=0)
    scale=np.quantile(X,.75,axis=0)-np.quantile(X,.25,axis=0)
    active=scale>1e-12
    if not active.any() or np.any(np.abs(q[~active]-center[~active])>1e-12):
        return {"status":"PASS","reason":"unsupported_feature_regime"}
    distance=np.sqrt(np.mean(((X[:,active]-q[active])/scale[active])**2,axis=1))
    k=max(5,int(math.sqrt(len(X))))
    idx=np.argsort(distance,kind="stable")[:k]
    if distance[idx[-1]]>max_distance:
        return {"status":"PASS","reason":"out_of_distribution"}
    pairs=Y[idx]
    return {"status":"RESEARCH","n":len(X),"k":k,
            "sessions":[known[i][0] for i in idx],
            "max_distance":float(distance[idx[-1]]),
            "joint_scenarios":pairs.tolist(),
            "prob_up":float(np.mean(pairs[:,0]>0)),
            "return_quantiles":np.quantile(pairs[:,0],[.1,.5,.9]).tolist(),
            "live_authorized":False,"calibrated":False}


def sector_residual(stock_returns, benchmark_returns, *, ridge=1e-6):
    """Historical beta and last-observation residual; not an arbitrage trade."""
    y=vector(stock_returns); x=vector(benchmark_returns)
    if len(y)!=len(x) or len(y)<21 or not math.isfinite(ridge) or ridge<=0:
        raise ValueError("aligned returns and positive ridge required")
    # Fit on earlier returns, score only the latest completed observation.
    a=x[:-1]-x[:-1].mean(); b=y[:-1]-y[:-1].mean()
    beta=float(a@b/(a@a+ridge))
    intercept=float(y[:-1].mean()-beta*x[:-1].mean())
    return {"beta":beta,"residual":float(y[-1]-intercept-beta*x[-1]),
            "live_authorized":False}


def ensemble_weights(rows, decision_at, families, *, min_slots=60,
                     shrink=.5, risk_aversion=10., family_cap=.5):
    """Nonnegative research blend of comparable net returns per risk unit.

    Rows: slot_id, label_available_at, returns (mapping of every arm to return).
    Explicit PASS is zero; unresolved or missing arms must not be encoded zero.
    All rows must represent common, nonoverlapping, independently audited slots.
    Family cap prevents parameter variants from dominating by sheer count.
    """
    t=stamp(decision_at)
    names=sorted(families)
    if (len(names)<2 or min_slots<20 or not 0<shrink<=1 or
        not math.isfinite(risk_aversion) or risk_aversion<=0 or not 0<family_cap<=1):
        raise ValueError("invalid ensemble configuration")
    groups=sorted(set(families.values()))
    if len(groups)*family_cap<1-1e-12:
        raise ValueError("infeasible family cap")
    seen=set(); data=[]
    for r in rows:
        if stamp(r["label_available_at"])>=t:
            continue
        sid=r["slot_id"]
        if not sid or sid in seen or set(r["returns"])!=set(names):
            raise ValueError("duplicate or incomplete common slot")
        seen.add(sid)
        data.append(vector([r["returns"][n] for n in names]))
    if len(data)<min_slots:
        return {"status":"PASS","reason":"ensemble_warmup"}
    R=np.stack(data)
    mu=R.mean(axis=0)*.5 # provisional mean shrinkage toward zero
    cov=np.cov(R,rowvar=False)
    # Shrink toward diagonal, add ridge to avoid singularity.
    cov=(1-shrink)*cov+shrink*np.diag(np.diag(cov))+1e-8*np.eye(len(names))
    masks=[np.array([families[n]==g for n in names],dtype=float) for g in groups]
    start=sum(m/(len(groups)*m.sum()) for m in masks)
    constraints=[{"type":"eq","fun":lambda w:w.sum()-1}]
    constraints += [{"type":"ineq","fun":lambda w,m=m:family_cap-m@w} for m in masks]
    result=minimize(lambda w:risk_aversion*(w@cov@w)-mu@w,start,
                    jac=lambda w:2*risk_aversion*cov@w-mu,
                    method="SLSQP",bounds=[(0.,1.)]*len(names),constraints=constraints,
                    options={"ftol":1e-12,"maxiter":500})
    w=result.x
    if (not result.success or not np.isfinite(w).all() or min(w)<-1e-8 or
        abs(w.sum()-1)>1e-7 or any(m@w>family_cap+1e-7 for m in masks)):
        return {"status":"PASS","reason":"ensemble_optimizer_failure"}
    return {"status":"RESEARCH","weights":dict(zip(names,map(float,w))),
            "n":len(data),"live_authorized":False,"promotion_authorized":False}
