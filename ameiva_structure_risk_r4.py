"""R4 structure confirmation and portfolio scenario research; no trading authority."""
from datetime import timedelta
from statistics import mean
from collections import defaultdict
from event_forecast import stamp,number
from ameiva_alpha_r3 import positive,structure

def retest(bars,decision_at,*,lookback=12,window=4,tolerance=.20):
    """Prior-range sweep, subsequent touch, then later confirmed close.
    No same-bar sequence assumption. Frozen level from the initial sweep.
    """
    from ameiva_integrity import session_class
    at=stamp(decision_at)
    if type(window) is not int or not 2<=window<=12 or not 0<=number(tolerance)<=.5:
        raise ValueError("configuration")
    if type(lookback) is not int or not 3<=lookback<=60:raise ValueError("lookback")
    out=dict(status="NO_CONFIRMED_RETEST",decision="PASS",probability=None)
    if len(bars)<lookback+3 or session_class(at.isoformat())!="REGULAR":return out
    # Only use a contiguous trailing path; each row must be known at decision.
    tail=bars[-(lookback+window+2):]; prev=None; step=None
    for b in tail:
        a,z,v=map(stamp,(b["start_at"],b["end_at"],b["available_at"]))
        duration=(z-a).total_seconds()
        if duration not in (60,300) or not a<z<=v<=at or session_class(a.isoformat(),duration)!="REGULAR":
            raise ValueError("invalid bar timing")
        if prev is not None and (a!=prev or duration!=step):raise ValueError("noncontiguous bars")
        o,h,l,c=map(positive,(b["open"],b["high"],b["low"],b["close"]))
        if not l<=min(o,c)<=max(o,c)<=h:raise ValueError("invalid OHLC")
        prev=z;step=duration
    if (at-prev).total_seconds()>step:return dict(out,status="STALE")
    # A new confirmation must occur on the final bar. A previously confirmed
    # setup cannot be reissued as if it had just occurred.
    matches=[]
    for i in range(lookback,max(lookback,len(tail)-2)):
        if len(tail)-1-i>window:continue
        # At the sweep bar availability instant, all earlier inputs must exist.
        sweep=tail[i];known=stamp(sweep["available_at"])
        prior=tail[i-lookback:i]
        if any(stamp(x["available_at"])>known for x in prior):continue
        r=structure(prior+[sweep],known.isoformat(),lookback=lookback)
        kind=r.get("pattern")
        if kind not in ("LOW_SWEEP_RECLAIM","HIGH_SWEEP_REJECT"):continue
        bull=kind=="LOW_SWEEP_RECLAIM";level=r["prior_low"] if bull else r["prior_high"]
        scale=mean(x["high"]-x["low"] for x in prior)
        band=scale*tolerance;touch=None
        for j in range(i+1,len(tail)):
            b=tail[j]
            if stamp(b["available_at"])<=known:break
            if bull and b["close"]<level-band or not bull and b["close"]>level+band:break
            if touch is None:
                if (b["low"]<=level+band and b["high"]>=level-band):touch=j
                continue
            if stamp(b["available_at"])<=stamp(tail[touch]["available_at"]):break
            # Confirmation beyond the retest bar's opposite extreme.
            confirmed=b["close"]>tail[touch]["high"] if bull else b["close"]<tail[touch]["low"]
            if confirmed:
                if j==len(tail)-1:matches.append(dict(side="C" if bull else "P",level=level,
                    sweep_at=sweep["end_at"],retest_at=tail[touch]["end_at"],confirmation_at=b["end_at"]))
                break
    if len(matches)!=1:return dict(out,status="AMBIGUOUS" if matches else out["status"])
    return dict(out,status="CONFIRMED_RETEST_RESEARCH",**matches[0])

def portfolio_scenarios(positions,scenarios,*,research_equity,limits):
    """Long premium only; joint supplied scenarios, no independence assumption.
    Scenario losses refer to remaining value vs current declared risk debit.
    No automatic sizing, account access, or trade recommendation.
    """
    eq=positive(research_equity)
    required=("gross_fraction","issuer_fraction","sector_fraction","scenario_loss_fraction")
    caps={k:positive(limits[k]) for k in required}
    if any(x>1 for x in caps.values()):raise ValueError("limit fraction")
    ids=set();issuer=defaultdict(float);sector=defaultdict(float);risk={}
    for p in positions:
        cid=p["id"];q=p["quantity"]
        if not cid or cid in ids or p.get("long_only") is not True or not p.get("issuer") or not p.get("sector") or type(q) is not int or q<1:
            raise ValueError("unsupported or duplicate position")
        ids.add(cid);r=q*positive(p["full_risk_per_contract"])
        risk[cid]=r;issuer[p["issuer"]]+=r;sector[p["sector"]]+=r
    if not ids or not scenarios:raise ValueError("positions and joint scenarios required")
    gross=sum(risk.values());results=[];names=set()
    for s in scenarios:
        name=s["name"]
        if not name or name in names or set(s["pnl_by_position"])!=ids:raise ValueError("incomplete joint scenario")
        names.add(name);values={k:number(v) for k,v in s["pnl_by_position"].items()}
        if any(v < -risk[k]-1e-8 for k,v in values.items()):raise ValueError("loss exceeds declared full risk")
        results.append(dict(name=name,pnl=sum(values.values())))
    worst=max(0,-min(x["pnl"] for x in results))
    observed=dict(gross_fraction=gross/eq,issuer_fraction=max(issuer.values())/eq,
                  sector_fraction=max(sector.values())/eq,scenario_loss_fraction=worst/eq)
    breached=[k for k in required if observed[k]>caps[k]]
    return dict(status="LIMIT_BREACH" if breached else "WITHIN_DECLARED_RESEARCH_LIMITS",
                gross_risk=gross,issuer_risk=dict(issuer),sector_risk=dict(sector),worst_scenario_loss=worst,
                fractions=observed,breached=breached,scenarios=results,decision="PASS",live_authorized=False,
                limitation="Caller-supplied scenarios and limits; not calibrated probabilities or actual portfolio risk.")
