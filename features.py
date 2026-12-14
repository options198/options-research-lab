"""Deterministic completed-bar features; timestamps denote bar availability, not opening time."""
from dataclasses import dataclass
from datetime import datetime,timedelta
import math,statistics
@dataclass(frozen=True)
class Bar:
    available_at: datetime
    close: float

def market_features(stock,benchmark,asof):
    """Last 21 aligned completed 5-minute bars of the SAME regular session.
    Caller supplies exchange-calendar validated bars, including feed latency.
    Realized vol annualization is a rough intraday proxy, not an IV prediction.
    """
    if asof.tzinfo is None: raise ValueError('timezone required')
    def past(bars):
        a=sorted((b for b in bars if b.available_at<=asof),key=lambda b:b.available_at)[-21:]
        if len(a)<21 or asof-a[-1].available_at>timedelta(minutes=5): raise ValueError('insufficient/freshness failure')
        if any(not math.isfinite(b.close) or b.close<=0 for b in a): raise ValueError('invalid close')
        if any(abs((y.available_at-x.available_at).total_seconds()-300)>1 for x,y in zip(a,a[1:])): raise ValueError('non-contiguous 5-minute bars')
        return a
    s,b=past(stock),past(benchmark)
    if [x.available_at for x in s]!=[x.available_at for x in b]: raise ValueError('benchmark alignment failure')
    mom=math.log(s[-1].close/s[-7].close); bm=math.log(b[-1].close/b[-7].close)
    rv=statistics.stdev(math.log(y.close/x.close) for x,y in zip(s,s[1:]))*math.sqrt(252*78)
    return {'feature_at':s[-1].available_at,'momentum':mom,'relative_strength':mom-bm,'realized_vol':rv,'regime':'up' if bm>.0025 else 'down' if bm<-.0025 else 'range'}
