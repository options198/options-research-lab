"""Direct empirical stock/IV to long-option repricing. Research only, no orders."""
from collections import Counter
from datetime import timedelta
from math import exp, log, isfinite
from catalyst_engine import known, num, option_value
from catalyst_integration import ResearchPolicy, worst_weighted_pnl
from event_forecast import event, forecast, stamp, HORIZONS
from american_pricing import checked_american_value
from iv_surface import scenario_ivs

def weighted_quantile(values, weights, p):
    """Inverse empirical CDF, including unequal weights."""
    c=0.
    for x,w in sorted(zip(values,weights)):
        c+=w
        if c>=p: return x
    return max(values)

def snapshot(record, at, max_age):
    known(record,at)
    if record.get("rights_cleared") is not True or record.get("quote_verified") is not True:
        raise ValueError("unverified snapshot or rights")
    qt=stamp(record["quote_at"])
    if not 0 <= (at-qt).total_seconds() <= max_age or qt>stamp(record["captured_at"]):
        raise ValueError("stale, future or uncaptured quote")
    return qt

def research_rank(rows, query, market, contracts, h, *, mode="catalyst",
                  policy=ResearchPolicy(), max_age=60, max_skew=30,
                  fee=.65, slip=.02, stress_slip=.10, stress_spread_mult=2., clock=None, pricing="european", surface=None, surface_pairs=None):
    """Compute forecast internally; retain pairing and weights; never authorize trades."""
    policy.validate()
    rows=list(rows)
    max_age=num(max_age,1,300); max_skew=num(max_skew,0,max_age)
    fee=num(fee,0,100); slip=num(slip,0,10); stress_slip=num(stress_slip,slip,10)
    stress_spread_mult=num(stress_spread_mult,1,10)
    at,_=event(query)
    if pricing not in ("european","american"): raise ValueError("unknown pricing")
    price = checked_american_value if pricing=="american" else option_value
    if (surface is None)!=(surface_pairs is None): raise ValueError("incomplete surface inputs")
    if surface is not None and (surface.symbol!=query["issuer"] or surface.observed_at!=at or surface.available_at>at): raise ValueError("surface snapshot mismatch")
    if h not in (clock.horizons if clock else HORIZONS): raise ValueError("unsupported horizon")
    if stamp(market["decision_at"])!=at or market.get("symbol")!=query["issuer"]:
        raise ValueError("event/market identity mismatch")
    qt=snapshot(market,at,max_age)
    s=num(market["spot"],.01,1e6)
    rate=num(market["rate"],-.1,.3); div=num(market["dividend_yield"],0,.3)
    f=forecast(rows,query,h,mode=mode,clock=clock)
    base=dict(symbol=query["issuer"],event_id=query["id"],horizon_minutes=h,
              decision_at=at.isoformat(),forecast=f,calibrated=False,
              live_authorized=False,decision="PASS",ranked=[],rejected=[],
              research_candidates=[],policy_status="PROVISIONAL",session_validated=False, pricing=pricing, surface_mode=surface is not None,
              horizon_basis=clock.basis if clock else "elapsed_utc")
    if f["status"]!="RESEARCH_DISTRIBUTION": return dict(base,status="NO_FORECAST")
    paths=f["paths"]; weights=[p["weight"] for p in paths]
    spots=[s*exp(p["log_return"]) for p in paths]
    end=clock.end(at,h) if clock else at+timedelta(minutes=h)
    base["target_at"]=end.isoformat()
    contracts=list(contracts)
    ids=Counter(q.get("id") for q in contracts if isinstance(q,dict) and isinstance(q.get("id"),str))
    for q in contracts:
        try:
            cid=q["id"]
            if not isinstance(cid,str) or not cid.strip() or ids[cid]!=1: raise ValueError("duplicate or missing contract ID")
            ct=snapshot(q,at,max_age)
            if abs((ct-qt).total_seconds())>max_skew: raise ValueError("underlying/option quote skew")
            side=q["side"]
            if clock and (q.get("product_calendar")!=clock.basis or not clock.is_open(ct) or not clock.is_open(qt)): raise ValueError("unsupported product session or closed quote")
            if pricing=="american" and q.get("exercise_style")!="american": raise ValueError("exercise style not verified")
            if pricing=="american" and q.get("discrete_dividend_risk") is not False: raise ValueError("discrete dividend status unsupported")
            if q.get("symbol")!=market["symbol"] or side not in ("C","P") or q.get("multiplier")!=100 or q.get("standard_deliverable") is not True or q.get("iv_valid") is not True:
                raise ValueError("unsupported contract or IV")
            expiry=stamp(q["expires_at"])
            if expiry<=end: raise ValueError("expiry at or before horizon; settlement unsupported")
            dte=(expiry-at).total_seconds()/86400
            num(dte,0,60)
            k=num(q["strike"],.01,1e6); bid=num(q["bid"],.01,1e5); ask=num(q["ask"],.5,1e5)
            iv=num(q["iv"],.03,3); num(q["bid_size"],1,1e9); num(q["ask_size"],1,1e9)
            mid=(bid+ask)/2; half=(ask-bid)/2
            if bid>ask or (ask-bid)/mid>.12 or abs(log(k/s))>.15:
                raise ValueError("liquidity/moneyness filter")
            anchor=mid-price(s,k,dte/365,iv,rate,div,side)
            if abs(anchor)>max(.25,.25*mid): raise ValueError("large pricing discrepancy")
            # Absolute ATM-IV change is a proxy for the contract's IV change.
            # Reject out-of-bound paths rather than silently clipping or dropping tails.
            if surface is None:
                future_iv=[num(iv+p["iv_change"],.03,3) for p in paths]
            else:
                # Check analog identity and availability using original training rows.
                rowmap={r["id"]:r for r in rows}
                for p in paths:
                    hist=rowmap[p["event_id"]]
                    before,after=surface_pairs[p["event_id"]]
                    d=stamp(hist["decision_at"])
                    target=clock.end(d,h) if clock else d+timedelta(minutes=h)
                    if before.symbol!=hist["issuer"] or after.symbol!=hist["issuer"] or before.observed_at!=d or after.observed_at!=target or before.available_at>d or after.available_at>=at-timedelta(days=1):
                        raise ValueError("surface analog provenance mismatch")
                future_iv=scenario_ivs(current=surface,pairs=surface_pairs,paths=paths,side=side,strike=k,spot=s,future_spots=spots,entry_days=dte,exit_days=(expiry-end).total_seconds()/86400,quote_iv=iv)
            t=(expiry-end).total_seconds()/(365*86400)
            marks=[]
            for x,v in zip(spots,future_iv):
                intrinsic=max(0,x-k if side=="C" else k-x)
                marks.append(max(intrinsic,price(x,k,t,v,rate,div,side)+anchor))
            entry=100*(ask+slip)+fee
            stress_entry=100*(ask+stress_slip)+fee
            # Conservative fee convention charges exit fee even for zero proceeds.
            pnl=[100*max(0,m-half-slip)-fee-entry for m in marks]
            stressed=[100*max(0,m-half*stress_spread_mult-stress_slip)-fee-stress_entry for m in marks]
            ev=sum(w*x for w,x in zip(weights,pnl))
            joint=worst_weighted_pnl(stressed,weights,policy.weight_transfer)
            pop=sum(w for w,x in zip(weights,pnl) if x>0)
            returns=[x/entry for x in pnl]; worst=min(returns)
            reasons=[]
            if stress_entry+fee>policy.max_premium_risk: reasons.append("premium_budget")
            if pop<policy.min_positive_weight: reasons.append("positive_weight")
            if worst< -policy.max_scenario_loss: reasons.append("scenario_downside")
            if ev<=0: reasons.append("nominal_ev")
            if joint<=policy.min_stress_ev: reasons.append("joint_stress_ev")
            base["ranked"].append(dict(id=cid,side=side,strike=k,dte=dte,
                entry_cost=entry,stress_entry_cost=stress_entry,
                full_premium_and_fees_at_risk=entry+fee,stress_full_risk=stress_entry+fee,
                empirical_ev=ev,empirical_return=ev/entry,positive_weight=pop,
                p10_return=weighted_quantile(returns,weights,.1),
                p50_return=weighted_quantile(returns,weights,.5),
                p90_return=weighted_quantile(returns,weights,.9),
                worst_scenario_return=worst,execution_stress_ev=sum(w*x for w,x in zip(weights,stressed)),
                joint_stress_ev=joint,joint_stress_return=joint/stress_entry,
                paths=[dict(event_id=p["event_id"],weight=p["weight"],future_spot=x,future_iv=v,
                            pnl=y,stress_pnl=z) for p,x,v,y,z in zip(paths,spots,future_iv,pnl,stressed)],
                rejection_reasons=reasons))
        except (KeyError,TypeError,ValueError,AttributeError,OverflowError) as exc:
            base["rejected"].append(dict(id=q.get("id") if isinstance(q,dict) else None,reason=str(exc)))
    base["ranked"].sort(key=lambda r:(-r["joint_stress_return"],r["id"]))
    base["research_candidates"]=[r["id"] for r in base["ranked"] if not r["rejection_reasons"]]
    return dict(base,status="RESEARCH_ONLY",limitations=[
        "Empirical analog weights are not calibrated probabilities",
        "Calendar-based research horizon; product-specific executable exit validation absent" if clock else "Elapsed UTC horizon",
        "American lattice with continuous carry; discrete dividends omitted" if pricing=="american" else "European carry approximation with midpoint anchor",
        "Historical surface shape changes; interpolation not arbitrage-certified" if surface is not None else "Uniform ATM-IV proxy",
        "Exit quotes modeled, not observed; stress assumptions provisional",
        "Full premium can be lost; no live authorization"])
