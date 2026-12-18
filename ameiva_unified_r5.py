"""Unified R5 descriptive stock and market intelligence. No calibrated probabilities."""
from collections import Counter,defaultdict
from math import isfinite
from statistics import median
from ameiva_integrity import stamp,session_class

def numeric(x):
    if isinstance(x,bool):return None
    try:
        v=float(x)
        return v if isfinite(v) else None
    except (TypeError,ValueError,OverflowError):return None

def snapshot(market,decision_at):
    """Exact completed-bar cohort with age and duplicate controls.
    Scanner return fields remain reported, not independently authenticated.
    """
    at=stamp(decision_at)
    out=dict(status="MISSING",decision="PASS",live_authorized=False,rows=[],market_regime=None,coverage={})
    if session_class(at)!="REGULAR":return dict(out,status="OUTSIDE_REGULAR_SESSION")
    records=market.get("rows",[])
    counts=Counter(r.get("ticker") for r in records)
    eligible={}
    for r in records:
        sym=r.get("ticker")
        if not sym or counts[sym]!=1 or r.get("fresh") is not True or r.get("current_session")!="REGULAR" or r.get("session_class")!="REGULAR":continue
        try:
            end=stamp(r["bar_end_at"])
            if not 0<=(at-end).total_seconds()<=120 or session_class(end)!="REGULAR":continue
        except (TypeError,ValueError,KeyError):continue
        fields=[numeric(r.get(k)) for k in ("change","momentum_5m_pct","momentum_15m_pct","price","vwap_est")]
        if any(v is None for v in fields) or min(fields[3:])<=0:continue
        eligible[sym]=(end,r,fields)
    if "QQQ" not in eligible or "SPY" not in eligible:return dict(out,status="MISSING_INDEX_CONTEXT")
    end=eligible["QQQ"][0]
    if eligible["SPY"][0]!=end:return dict(out,status="MISALIGNED_INDEX_CONTEXT")
    aligned={k:(r,f) for k,(t,r,f) in eligible.items() if t==end}
    q=aligned["QQQ"][1];s=aligned["SPY"][1]
    regime="RISK_ON_TAPE" if all(f[1]>0 and f[2]>0 and f[3]>f[4] for f in (q,s)) else "RISK_OFF_TAPE" if all(f[1]<0 and f[2]<0 and f[3]<f[4] for f in (q,s)) else "MIXED_TAPE"
    groups=defaultdict(list)
    for sym,(r,f) in aligned.items():
        if r.get("sector") not in ("MARKET","MACRO",None):groups[r["sector"]].append((sym,f))
    rows=[]
    for sym,(r,f) in sorted(aligned.items()):
        sector=r.get("sector")
        if sector in ("MARKET","MACRO",None):continue
        bench="SMH" if sector in ("SEMIS","SEMI_EQUIPMENT") or sym in ("NVDA","AVGO") else "QQQ"
        if bench not in aligned:continue
        b=aligned[bench][1];d,m5,m15=(f[i]-b[i] for i in range(3))
        label="POSITIVE_DAILY_RS_FADING" if d>0 and m5<0 and m15<0 and f[1]<0 and f[2]<0 else "NEGATIVE_DAILY_RS_RECOVERING" if d<0 and m5>0 and m15>0 and f[1]>0 and f[2]>0 else "ALIGNED_STRENGTH" if min(d,m5,m15)>0 else "ALIGNED_WEAKNESS" if max(d,m5,m15)<0 else "MIXED"
        peers=groups[sector];peer=[x[1][2] for x in peers if x[0]!=sym]
        rank=(sum(x<f[2] for x in peer)+.5*sum(x==f[2] for x in peer))/len(peer) if len(peer)>=3 else None
        rows.append(dict(symbol=sym,sector=sector,benchmark=bench,relative_daily_pp=d,relative_5m_pp=m5,relative_15m_pp=m15,
                         momentum_state=label,above_vwap=f[3]>f[4],sector_peer_count=len(peer),sector_15m_percentile=rank,
                         decision="PASS",probability=None))
    return dict(out,status="DESCRIPTIVE" if rows else "NO_ALIGNED_STOCKS",bar_end_at=end.isoformat(),
                market_regime=regime,coverage=dict(input_rows=len(records),aligned_rows=len(aligned),ranked_stocks=len(rows)),
                rows=rows,limitations=["Regime is contemporaneous tape, not a fitted future regime model.",
                "Daily relative strength is not an opening gap; reported vendor returns and VWAP are not authenticated.",
                "Peer percentile compares available same-sector symbols only. No alpha or causal attribution."])

def disagreement(forecasts,*,threshold=.25):
    """Compare existing unconditional, price-only and catalyst output for each horizon.
    No blending or selection of unvalidated models.
    """
    if not 0<threshold<=1:raise ValueError("threshold")
    result={}
    for h,modes in forecasts.items():
        probs={};missing=[]
        for name in ("unconditional","price_only","catalyst"):
            r=modes.get(name,{}).get("result",{})
            p=numeric(r.get("up_weight"))
            if r.get("status")!="RESEARCH_DISTRIBUTION" or p is None or not 0<=p<=1:missing.append(name)
            else:probs[name]=p
        spread=max(probs.values())-min(probs.values()) if len(probs)==3 else None
        state="MISSING_MODELS" if missing else "DISAGREEMENT" if spread>=threshold or min(probs.values())<.5<max(probs.values()) else "NEUTRAL_MODEL" if .5 in probs.values() else "DIRECTIONALLY_ALIGNED"
        direction=("UP" if min(probs.values())>.5 else "DOWN") if state=="DIRECTIONALLY_ALIGNED" else None
        result[h]=dict(direction=direction,status=state,up_weights=probs,missing=missing,spread=spread,decision="PASS",calibrated=False)
    return result


def stock_fundamentals(profile,issuer,decision_at):
    """Explicit dated business snapshots and user/model valuation assumptions.
    Never infer consensus from the market price or claim an intrinsic value.
    """
    from event_forecast import number
    from ameiva_alpha_r3 import provenance,positive
    at=stamp(decision_at)
    if profile.get("issuer")!=issuer:raise ValueError("issuer mismatch")
    def verified(r):
        provenance(r,at)
        if r.get("issuer")!=issuer or r.get("public") is not True:raise ValueError("issuer/public metadata")
    cur,prior=profile["current"],profile["prior"]
    for r in (cur,prior):verified(r)
    if cur.get("basis")!=prior.get("basis") or not cur.get("basis") or cur.get("currency")!=prior.get("currency") or not cur.get("currency") or cur.get("period_months")!=prior.get("period_months") or cur.get("period_months") not in (3,12):
        raise ValueError("incompatible financial statements")
    from datetime import date
    c,p=(date.fromisoformat(r["period_end"]) for r in (cur,prior))
    if not 350<=(c-p).days<=380 or any(date.fromisoformat(r["period_end"])>stamp(r["published_at"]).date() for r in (cur,prior)):
        raise ValueError("require comparable year-over-year periods")
    rev,old=positive(cur["revenue"]),positive(prior["revenue"])
    eps,old_eps=number(cur["eps"]),number(prior["eps"])
    margin=number(cur["operating_income"])/rev
    old_margin=number(prior["operating_income"])/old
    return dict(status="DESCRIPTIVE_FUNDAMENTALS",issuer=issuer,period_end=cur["period_end"],
                revenue_yoy=rev/old-1,eps_change=eps-old_eps,operating_margin=margin,
                operating_margin_change=margin-old_margin,decision="PASS",
                limitation="Reported financial statement metrics; not future growth or causal price forecast.")

def catalyst_propagation(event,peers,issuer,decision_at):
    """Matched peer reactions over an event window; not a causal spillover estimate."""
    from ameiva_alpha_r3 import provenance,positive
    from math import log
    at=stamp(decision_at);pub,_=provenance(event,at)
    if event.get("issuer")!=issuer or event.get("public") is not True:raise ValueError("event identity")
    if not peers:return dict(status="MISSING_PEERS",rows=[],decision="PASS")
    rows=[];seen=set();window=None
    for r in peers:
        provenance(r,at)
        sym=r["symbol"]
        if not sym or sym in seen or sym==issuer or not r.get("relationship") or not r.get("relationship_source_id"):
            raise ValueError("missing or duplicate peer relationship")
        if stamp(r["relationship_available_at"])>=pub:raise ValueError("peer map must precede catalyst")
        before,after=stamp(r["before_at"]),stamp(r["after_at"])
        if not before<pub<=after<=stamp(r["captured_at"])<=at or stamp(r["benchmark_before_at"])!=before or stamp(r["benchmark_after_at"])!=after:
            raise ValueError("unaligned reaction window")
        if window is None:window=(before,after,r["benchmark"])
        if window!=(before,after,r["benchmark"]):raise ValueError("incompatible peer windows")
        seen.add(sym)
        change=log(positive(r["spot_after"])/positive(r["spot_before"]))
        bench=log(positive(r["benchmark_after"])/positive(r["benchmark_before"]))
        rows.append(dict(symbol=sym,relationship=r["relationship"],log_return=change,benchmark_relative_log=change-bench))
    return dict(status="DESCRIPTIVE_PEER_REACTION",rows=rows,decision="PASS",
                limitation="Co-movement is not evidence of causal catalyst transmission.")
