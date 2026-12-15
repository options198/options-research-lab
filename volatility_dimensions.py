"""Point-in-time volatility feature contract. Research only, never an execution signal.

Session variance uses 5-minute regular-session returns plus the separately
measured overnight gap. Surface nodes require consistent delta conventions
and synchronized snapshots. Upstream attestations are NOT independent proof.
"""
from datetime import datetime,timedelta,timezone
import math
import statistics
import exchange_calendars as xc

BASIS="OVERNIGHT_PLUS_REGULAR_SESSION_RV_V1"

def stamp(x):
    t=datetime.fromisoformat(x.replace("Z","+00:00")) if isinstance(x,str) else x
    if not isinstance(t,datetime) or t.utcoffset() is None: raise ValueError("aware timestamp required")
    return t.astimezone(timezone.utc)

def number(x,lo,hi):
    if isinstance(x,bool) or not isinstance(x,(int,float)) or not math.isfinite(x) or not lo<=x<=hi:
        raise ValueError("numeric bounds")
    return float(x)

def known(r,at,symbol):
    if r.get("symbol")!=symbol or not r.get("source_id") or not r.get("fingerprint") or not r.get("rights_record_id"):
        raise ValueError("identity/provenance")
    if r.get("verified") is not True or not stamp(r["observed_at"])<=stamp(r["available_at"])<=at:
        raise ValueError("unverified or unavailable")
    return stamp(r["observed_at"])

def session_variance(bars,previous_close,*,symbol,session,decision_at,calendar=None):
    """Unannualized log-return variance, signed gap and downside semivariance.
    Prior close must be corporate-action compatible with current opening price.
    No synthetic gap-filling or overnight path inference.
    """
    cal=calendar or xc.get_calendar("XNYS"); at=stamp(decision_at)
    if not cal.is_session(session): raise ValueError("invalid session")
    start=cal.session_open(session).to_pydatetime(); end=cal.session_close(session).to_pydatetime()
    prior=cal.previous_session(session)
    if known(previous_close,at,symbol)!=cal.session_close(prior).to_pydatetime() or previous_close.get("adjustment_compatible") is not True:
        raise ValueError("prior close mismatch")
    if at<end: raise ValueError("unfinished session")
    bars=list(bars); n=int((end-start).total_seconds()/300)
    if len(bars)!=n: raise ValueError("missing bars")
    closes=[]
    for i,b in enumerate(bars):
        if known(b,at,symbol)!=start+timedelta(minutes=5*(i+1)) or stamp(b["start_at"])!=start+timedelta(minutes=5*i):
            raise ValueError("bar grid mismatch")
        if b.get("adjustment_basis")!=previous_close.get("adjustment_basis") or not b.get("adjustment_basis"):
            raise ValueError("adjustment basis mismatch")
        closes.append(number(b["close"],.0001,1e8))
    opening=number(bars[0]["open"],.0001,1e8)
    gap=math.log(opening/number(previous_close["close"],.0001,1e8))
    rs=[math.log(b/a) for a,b in zip([opening]+closes[:-1],closes)]
    rv=sum(x*x for x in rs)
    return dict(symbol=symbol,session=session,observed_at=end.isoformat(),
                available_at=max([stamp(previous_close["available_at"])]+[stamp(b["available_at"]) for b in bars]).isoformat(),
                basis=BASIS,regular_variance=rv,rv=rv+gap*gap,
                downside_semivariance=sum(x*x for x in [gap]+rs if x<0),
                overnight_log_return=gap,overnight_squared_return=gap*gap,
                close_return=math.log(closes[-1]/float(previous_close["close"])),
                bar_count=n,live_authorized=False)

def vol_of_vol(rows,*,symbol,decision_at,window=20,calendar=None):
    """SD of successive daily log realized-volatility changes, not annualized."""
    at=stamp(decision_at); cal=calendar or xc.get_calendar("XNYS"); rows=list(rows)
    if type(window) is not int or window<5 or len(rows)!=window+1: raise ValueError("fixed window")
    vals=[]; prev=None
    for r in rows:
        if r.get("symbol")!=symbol or r.get("basis")!=BASIS or not stamp(r["observed_at"])<=stamp(r["available_at"])<=at:
            raise ValueError("history identity/chronology")
        s=r["session"]
        if not cal.is_session(s) or stamp(r["observed_at"])!=cal.session_close(s).to_pydatetime() or (prev is not None and cal.next_session(prev).date().isoformat()!=s):
            raise ValueError("incomplete session history")
        vals.append(.5*math.log(number(r["rv"],1e-12,4)));prev=s
    return statistics.stdev(b-a for a,b in zip(vals,vals[1:]))

def surface_features(nodes,*,symbol,decision_at,max_age=60):
    """Two expiry, six node diagnostic: ATM call/put average, 25d P-C skew,
    total variance slope. Delta basis is explicit; no extrapolation or
    claim of arbitrage-free surface. Same spot snapshot ID required.
    """
    at=stamp(decision_at); nodes=list(nodes)
    if len(nodes)!=8 or not 0<max_age<=300: raise ValueError("eight nodes required")
    expiries=sorted(set(stamp(r["expires_at"]) for r in nodes))
    if len(expiries)!=2 or expiries[0]<=at: raise ValueError("two future expiries")
    if len({r.get("spot_snapshot_id") for r in nodes})!=1 or not nodes[0].get("spot_snapshot_id"):
        raise ValueError("spot alignment")
    if len({r.get("source_id") for r in nodes})!=1: raise ValueError("source alignment")
    if len({r.get("contract_id") for r in nodes})!=8 or any(not r.get("contract_id") for r in nodes): raise ValueError("contract identity")
    groups={}
    for r in nodes:
        qt=known(r,at,symbol)
        if (at-qt).total_seconds()>max_age or r.get("delta_basis")!="SPOT_DELTA_V1" or r.get("iv_basis")!="ACT365_ANNUAL_DECIMAL_V1":
            raise ValueError("stale or incompatible IV node")
        side=r["side"]; target=r["target_abs_delta"]; delta=number(r["delta"],-1,1)
        if side not in ("C","P") or target not in (.25,.5) or (delta<=0 if side=="C" else delta>=0) or abs(abs(delta)-target)>.05:
            raise ValueError("delta mismatch")
        key=(stamp(r["expires_at"]),side,target)
        if key in groups: raise ValueError("duplicate node")
        groups[key]=number(r["iv"],.03,3.)
    ts=[(e-at).total_seconds()/(365*86400) for e in expiries]
    atm=[(groups[e,"C",.5]+groups[e,"P",.5])/2 for e in expiries]
    skew=[groups[e,"P",.25]-groups[e,"C",.25] for e in expiries]
    total=[v*v*t for v,t in zip(atm,ts)]
    forward=(total[1]-total[0])/(ts[1]-ts[0])
    if forward<0: raise ValueError("negative forward variance diagnostic")
    return dict(symbol=symbol,observed_at=at.isoformat(),near_expiry=expiries[0].isoformat(),
                far_expiry=expiries[1].isoformat(),near_years=ts[0],far_years=ts[1],
                near_atm_iv=atm[0],far_atm_iv=atm[1],near_25d_put_minus_call=skew[0],
                far_25d_put_minus_call=skew[1],iv_term_slope=atm[1]-atm[0],
                forward_annual_variance=forward,near_total_variance=total[0],
                far_total_variance=total[1],live_authorized=False)

def event_variance_proxy(surface,event,baseline,*,decision_at):
    """Excess forward variance over a predeclared non-event comparator.
    Not an identified causal event premium; includes other intervening risks.
    """
    at=stamp(decision_at);symbol=surface["symbol"]
    known(event,at,symbol); known(baseline,at,symbol)
    if stamp(surface["observed_at"])!=at or not stamp(surface["near_expiry"])<stamp(event["scheduled_at"])<stamp(surface["far_expiry"]):
        raise ValueError("event not bracketed by expiries")
    if baseline.get("basis")!="ACT365_ANNUAL_VARIANCE_V1" or baseline.get("non_event_comparator") is not True:
        raise ValueError("baseline mismatch")
    b=number(baseline["annual_variance"],0,9)
    dt=surface["far_years"]-surface["near_years"]
    return dict(excess_total_variance=surface["far_total_variance"]-surface["near_total_variance"]-b*dt,
                causal_event_variance_verified=False,live_authorized=False)

def forecast_feature(report,*,symbol,decision_at):
    """Bridge the existing PR13 five-arm next-session forecast without selecting
    a winner or comparing unmatched horizons to option IV."""
    at=stamp(decision_at)
    if report.get("symbol")!=symbol or report.get("basis")!=BASIS or stamp(report["decision_at"])!=at or report.get("status")!="RESEARCH":
        raise ValueError("forecast mismatch")
    f=report["forecasts"]
    if set(f)!={"LAST_RV","MEAN22","EWMA_RV","LOG_HAR","GARCH11"}: raise ValueError("missing forecast arm")
    return dict(target_session=report["target_session"],forecast_variances={k:number(v,1e-12,4) for k,v in f.items()},
                calibrated=False,promotion_authorized=False,live_authorized=False)
