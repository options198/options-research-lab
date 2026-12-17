"""R3 independent research experiments. All outputs are research-only.
Never consume social-media claims as training data or authorize a trade.
"""
from datetime import timedelta
from math import log, isfinite
from statistics import mean, median
from event_forecast import stamp, number
from american_pricing import checked_american_value

def positive(x):
    x=number(x)
    if x<=0: raise ValueError("positive number required")
    return x

def provenance(r, cutoff):
    if not r.get("source_id") or not r.get("fingerprint") or r.get("rights_cleared") is not True:
        raise ValueError("missing provenance or rights")
    pub,cap=stamp(r["published_at"]),stamp(r["captured_at"])
    if not pub<=cap<=cutoff: raise ValueError("future or unavailable input")
    return pub,cap

def catalyst_discrepancy(expectation, actual, market):
    """Same issuer/period/metric/unit, pre-event consensus vs actual.
    Scaled surprise is not a probability; reaction uses reported market observations.
    """
    at=stamp(market["decision_at"])
    pub,_=provenance(actual,at)
    _,cap=provenance(expectation,at)
    provenance(market,at)
    if cap>=pub: raise ValueError("expectation vintage must precede release")
    keys=("issuer","period","metric","unit","basis")
    for k in keys:
        if not actual.get(k) or actual[k]!=expectation.get(k): raise ValueError("incompatible expectation")
    if market.get("issuer")!=actual["issuer"]: raise ValueError("issuer mismatch")
    if expectation.get("kind")!="consensus" or actual.get("kind")!="reported_actual":
        raise ValueError("consensus and issuer actual required")
    before=stamp(market["before_at"]); after=stamp(market["after_at"])
    if not before<pub<=after<=stamp(market["captured_at"])<=at:
        raise ValueError("price chronology")
    e,a=number(expectation["value"]),number(actual["value"])
    scale=positive(expectation["historical_surprise_scale"])
    if stamp(expectation["scale_available_at"])>cap: raise ValueError("future scale")
    reaction=log(positive(market["spot_after"])/positive(market["spot_before"]))
    relative=reaction-log(positive(market["benchmark_after"])/positive(market["benchmark_before"]))
    # Same observation windows are required explicitly; no assumed beta.
    if market.get("benchmark_before_at")!=market["before_at"] or market.get("benchmark_after_at")!=market["after_at"]:
        raise ValueError("unaligned benchmark")
    return dict(status="DESCRIPTIVE_CATALYST",surprise=a-e,scaled_surprise=(a-e)/scale,
                reaction_log=reaction,relative_log=relative,decision="PASS",probability=None,
                limitation="No remaining repricing estimate without fitted historical response model.")

def premium_residual(q, forecast, decision_at):
    """Quote versus independently generated volatility reference, not quote-implied IV.
    Negative ask residual is not a buy signal or demonstrated positive expectancy.
    """
    at=stamp(decision_at)
    from ameiva_integrity import option_quote_integrity
    gate=option_quote_integrity(q,decision_at)
    if gate.get("metadata_valid") is not True: raise ValueError("quote metadata rejected")
    if q.get("rights_cleared") is not True or forecast.get("rights_cleared") is not True:
        raise ValueError("rights required")
    provenance(forecast,at)
    if forecast.get("issuer")!=q.get("underlying") or forecast.get("contract_id")!=q.get("contract_id"):
        raise ValueError("forecast identity")
    if forecast.get("method")!="HISTORICAL_VOL_REFERENCE" or forecast.get("uses_target_quote") is not False:
        raise ValueError("circular volatility reference")
    if stamp(forecast["training_labels_available_through"])>=stamp(forecast["published_at"]):
        raise ValueError("unmatured training data")
    if not forecast.get("model_id") or not forecast.get("training_fingerprint"):
        raise ValueError("reference model provenance")
    if q.get("side") not in ("C","P"): raise ValueError("option side")
    t=(stamp(q["expires_at"])-at).total_seconds()/(365*86400)
    if t<=0: raise ValueError("expired")
    spot=positive(forecast["spot"]); k=positive(q["strike"])
    if not 0<=(at-stamp(forecast["spot_at"])).total_seconds()<=5:
        raise ValueError("stale or future spot")
    vol=positive(forecast["volatility"])
    if vol>3: raise ValueError("volatility outside research bounds")
    model=checked_american_value(spot,k,t,vol,number(forecast["rate"]),number(forecast["dividend"]),q["side"])
    bid,ask=positive(q["bid"]),positive(q["ask"])
    return dict(status="MODEL_REFERENCE_ONLY",model_value=model,mid_residual=(bid+ask)/2-model,
                ask_residual=ask-model,relative_ask_residual=(ask-model)/ask,decision="PASS",
                expected_value=None,independent_authentication=False)

def structure(bars, decision_at, *, lookback=12):
    """Independent sweep/reclaim proxy on contiguous, completed OHLC bars.
    Uses prior highs/lows excluding the current bar; no order-flow claim.
    """
    at=stamp(decision_at)
    if type(lookback) is not int or not 3<=lookback<=60: raise ValueError("lookback")
    if len(bars)<lookback+1: return dict(status="INSUFFICIENT_BARS",decision="PASS")
    from ameiva_integrity import session_class
    if session_class(decision_at)!="REGULAR":
        return dict(status="OUTSIDE_REGULAR_SESSION",decision="PASS")
    subset=bars[-lookback-1:]; ends=[]; vals=[]; step=None
    for b in subset:
        start,end,avail=map(stamp,(b["start_at"],b["end_at"],b["available_at"]))
        duration=(end-start).total_seconds()
        if duration not in (60,300) or not start<end<=avail<=at or session_class(start,duration)!="REGULAR":
            raise ValueError("bar chronology or session")
        if step is None: step=duration
        if step!=duration or (ends and start!=ends[-1]): raise ValueError("noncontiguous bars")
        o,h,l,c=map(positive,(b["open"],b["high"],b["low"],b["close"]))
        if not l<=min(o,c)<=max(o,c)<=h: raise ValueError("OHLC")
        ends.append(end);vals.append((o,h,l,c))
    if (at-ends[-1]).total_seconds()>step:
        return dict(status="STALE",decision="PASS")
    prior=vals[:-1];o,h,l,c=vals[-1]
    hi=max(x[1] for x in prior);lo=min(x[2] for x in prior)
    scale=mean(x[1]-x[2] for x in prior)
    if scale<=0:return dict(status="FLAT_REFERENCE",decision="PASS")
    lower=l<lo<c; upper=h>hi>c
    label="AMBIGUOUS_TWO_SIDED" if lower and upper else "LOW_SWEEP_RECLAIM" if lower else "HIGH_SWEEP_REJECT" if upper else "ACCEPTED_ABOVE" if c>hi else "ACCEPTED_BELOW" if c<lo else "NO_SETUP"
    return dict(status="DESCRIPTIVE_STRUCTURE",pattern=label,prior_low=lo,prior_high=hi,
                low_sweep_scale=max(0,lo-l)/scale,high_sweep_scale=max(0,h-hi)/scale,
                decision="PASS",probability=None)

def paired_direction(slots, *, holdout_start, frozen_at, minimum_days=30):
    """Matched frozen decisions vs baseline; every scheduled slot included.
    Underlying log-return proxies only. Day means avoid treating overlapping signals as independent.
    """
    start=stamp(holdout_start); frozen=stamp(frozen_at)
    if frozen>=start or start.date().isoformat()<="2026-12-16":
        raise ValueError("holdout must follow freeze and inspected development date")
    if type(minimum_days) is not int or minimum_days<30: raise ValueError("minimum days")
    ids=set(); by={}; unresolved=0; counts={"challenger":0,"baseline":0}
    for s in slots:
        if not s.get("id") or s["id"] in ids: raise ValueError("duplicate or missing slot")
        ids.add(s["id"])
        d,recorded,target=map(stamp,(s["decision_at"],s["recorded_at"],s["target_at"]))
        if not start<=d<=recorded<target: raise ValueError("noncausal decision")
        a,b=s["challenger"],s["baseline"]
        if type(a) is not int or type(b) is not int or a not in (-1,0,1) or b not in (-1,0,1):
            raise ValueError("invalid actions")
        counts["challenger"]+=a!=0;counts["baseline"]+=b!=0
        if s.get("outcome") is None: unresolved+=1;continue
        o=s["outcome"]
        if stamp(o["observed_at"])!=target or stamp(o["available_at"])<target or o.get("verified") is not True or not o.get("fingerprint"):
            raise ValueError("bad label")
        r=number(o["log_return"])
        by.setdefault(d.date().isoformat(),[]).append((a*r,b*r))
    days=[(mean(x[0] for x in rows),mean(x[1] for x in rows)) for rows in by.values()]
    ready=bool(ids) and not unresolved and len(days)>=minimum_days
    return dict(status="DESCRIPTIVE_HOLDOUT" if ready else "INSUFFICIENT_OR_INCOMPLETE",
                scheduled_slots=len(ids),unresolved=unresolved,days=len(days),active=counts,
                mean_daily_difference=mean(a-b for a,b in days) if ready else None,
                decision="PASS",independent_validation=False,option_pnl=None)
