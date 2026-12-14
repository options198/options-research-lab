"""Censored target/stop study on verified regular-session minute OHLC paths."""
from math import isfinite
from event_forecast import stamp, number

def classify(clock, decision, minutes, spot, target_return, stop_return, bars, *, observed_by, direction="up", symbol):
    spot=number(spot); target_return=number(target_return); stop_return=number(stop_return)
    if direction not in ('up','down') or not isinstance(symbol,str) or not symbol.strip(): raise ValueError('invalid direction or symbol')
    if spot<=0 or not 0<target_return<1 or not 0<stop_return<1: raise ValueError('invalid barriers')
    at=stamp(decision); cutoff=stamp(observed_by)
    if cutoff<at: raise ValueError('cutoff before decision')
    grid=clock.grid(at,minutes); rows={}
    for b in bars:
        t=stamp(b['end_at'])
        if t not in grid or t>cutoff: continue
        if b.get("symbol")!=symbol: raise ValueError("path symbol mismatch")
        if t in rows: raise ValueError('duplicate path minute')
        rows[t]=b
    def result(status,i,t):
        return dict(status=status,observed_trading_minutes=i,bar_end=t.isoformat() if t else None,
                    exact_touch_time_known=False,live_authorized=False)
    for i,t in enumerate(grid,1):
        if t>cutoff or t not in rows: return result('UNRESOLVED',i-1,grid[i-2] if i>1 else None)
        b=rows[t]
        if b.get('verified') is not True or b.get('rights_cleared') is not True or not b.get('source_id') or not b.get('fingerprint') or not t<=stamp(b['available_at'])<=cutoff:
            return result('UNRESOLVED',i-1,grid[i-2] if i>1 else None)
        lo,hi,op,cl=(number(b[k]) for k in ('low','high','open','close'))
        if not 0<lo<=min(op,cl)<=max(op,cl)<=hi: raise ValueError('invalid OHLC')
        target=hi>=spot*(1+target_return) if direction=='up' else lo<=spot*(1-target_return)
        stop=lo<=spot*(1-stop_return) if direction=='up' else hi>=spot*(1+stop_return)
        if target and stop: return result('AMBIGUOUS',i,t)
        if target: return result('TARGET',i,t)
        if stop: return result('STOP',i,t)
    return result('NO_TOUCH',minutes,grid[-1])

def bounds(results):
    """All opportunities in denominator, unresolved paths never treated as losses or wins."""
    results=list(results)
    if not results: raise ValueError('empty cohort')
    counts={k:0 for k in ('TARGET','STOP','AMBIGUOUS','UNRESOLVED','NO_TOUCH')}
    for r in results: counts[r['status']]+=1
    n=len(results); unknown=counts['AMBIGUOUS']+counts['UNRESOLVED']
    return dict(n=n,counts=counts,target_lower=counts['TARGET']/n,target_upper=(counts['TARGET']+unknown)/n,
                stop_lower=counts['STOP']/n,stop_upper=(counts['STOP']+unknown)/n,
                interpretation='Identification bounds, not confidence intervals',live_authorized=False)
