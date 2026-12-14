"""Predeclared research diagnostics; no deployment authority."""
from collections import defaultdict
from math import isfinite,sqrt
from statistics import mean
from random import Random
from event_forecast import stamp,number

def regime(*, return20, realized_vol, prior_vol_median):
    """Fixed research taxonomy; inputs must be point-in-time by upstream contract."""
    r,v,m=map(number,(return20,realized_vol,prior_vol_median))
    if v<=0 or m<=0:raise ValueError("invalid volatility")
    return ("HIGH_VOL" if v/m>=1.5 else "NORMAL_VOL", "UP" if r>=.03 else "DOWN" if r<=-.03 else "RANGE")

def decay_curve(reports,min_common=30):
    """Matched analog endpoint means, not first passage or a fitted half-life."""
    rs=list(reports)
    if not rs:raise ValueError("empty curve")
    identity={(r["event_id"],r["symbol"],r["decision_at"],r.get("horizon_basis","elapsed_utc"),r["mode"]) for r in rs}
    if len(identity)!=1 or len({r["horizon_minutes"] for r in rs})!=len(rs):raise ValueError("incompatible forecast curve")
    if any(r["status"]!="RESEARCH_DISTRIBUTION" for r in rs):return {"status":"PASS","reason":"missing_horizon"}
    maps=[]
    for r in rs:
        m={p["event_id"]:number(p["log_return"]) for p in r["paths"]}
        if len(m)!=len(r["paths"]):raise ValueError("duplicate analog")
        maps.append(m)
    common=set.intersection(*(set(m) for m in maps))
    if len(common)<min_common:return {"status":"PASS","reason":"insufficient_joint_analogs","common":len(common)}
    return {"status":"RESEARCH_ONLY","common":len(common),"curve":[{"minutes":r["horizon_minutes"],"mean_log_return":mean(m[k] for k in sorted(common))} for r,m in sorted(zip(rs,maps),key=lambda z:z[0]["horizon_minutes"])],"calibrated":False}

def calibration_fit(rows, *, cutoff, bins=5, min_per_bin=20, embargo_hours=24):
    """Fit fixed-bin reliability map from matured prospective forecasts only."""
    from datetime import timedelta
    at=stamp(cutoff)-timedelta(hours=embargo_hours)
    if not isinstance(bins,int) or not 2<=bins<=20 or min_per_bin<1 or embargo_hours<0:raise ValueError("configuration")
    groups=[[] for _ in range(bins)];seen=set()
    for r in rows:
        d=stamp(r["decision_at"]);a=stamp(r["label_available_at"])
        if d>=at or a>=at:continue
        if not d<stamp(r["target_at"])<=a or r["id"] in seen or r.get("verified") is not True:raise ValueError("invalid calibration evidence")
        p=number(r["p"]); y=r["y"]
        if not 0<=p<=1 or type(y) is not bool:raise ValueError("invalid forecast/outcome")
        seen.add(r["id"]);groups[min(bins-1,int(p*bins))].append(y)
    return {"fit_cutoff":cutoff,"bins":bins,"counts":[len(g) for g in groups],"rates":[(sum(g)+1)/(len(g)+2) if len(g)>=min_per_bin else None for g in groups],"fit_ids":sorted(seen),"independently_validated":False}

def calibrated_probability(model,p,*,decision_at,event_id):
    p=number(p)
    if not 0<=p<=1 or stamp(decision_at)<stamp(model["fit_cutoff"]) or event_id in model["fit_ids"]:raise ValueError("not out of fit sample")
    return model["rates"][min(model["bins"]-1,int(p*model["bins"]))]

def portfolio_exposure(positions, *, account_equity):
    """Long premium only; conservative sum of stress debits, no diversification credit."""
    equity=number(account_equity)
    if equity<=0:raise ValueError("account equity")
    names=defaultdict(float);sectors=defaultdict(float);total=0.;ids=set()
    for p in positions:
        if p["id"] in ids or p.get("long_only") is not True or not p["issuer"] or not p["sector"]:raise ValueError("unsupported or duplicate exposure")
        qty=p["quantity"];risk=number(p["stress_full_risk"])
        if type(qty) is not int or qty<1 or risk<=0:raise ValueError("invalid exposure")
        ids.add(p["id"]);value=qty*risk;total+=value;names[p["issuer"]]+=value;sectors[p["sector"]]+=value
    return {"gross_premium_risk":total,"equity_fraction":total/equity,"issuer_risk":dict(names),"sector_risk":dict(sectors),"live_authorized":False}

def paired_benchmark(rows,*,expected_ids,seed=719,draws=2000):
    """Compare frozen policies on identical slots; bootstrap whole supplied clusters."""
    rows=list(rows);ids=list(expected_ids)
    if len(set(ids))!=len(ids) or len({r["id"] for r in rows})!=len(rows) or set(ids)!={r["id"] for r in rows}:raise ValueError("cohort mismatch")
    groups=defaultdict(list)
    for r in rows:
        if r["candidate"] is None or r["baseline"] is None:return {"status":"INCOMPLETE","slots":len(rows)}
        if not r.get("cluster"):raise ValueError("missing cluster")
        groups[r["cluster"]].append(number(r["candidate"])-number(r["baseline"]))
    if len(groups)<20:return {"status":"INSUFFICIENT_CLUSTERS","clusters":len(groups)}
    if not 100<=draws<=10000:raise ValueError("bootstrap draws")
    blocks=list(groups.values());rng=Random(seed);dist=[]
    for _ in range(draws):
        v=[x for b in rng.choices(blocks,k=len(blocks)) for x in b]
        dist.append(mean(v))
    dist.sort()
    return {"status":"RESEARCH_ONLY","slots":len(rows),"clusters":len(blocks),"mean_delta":mean(x for b in blocks for x in b),"ci95":[dist[int(.025*draws)],dist[int(.975*draws)]],"promotion_authorized":False}
