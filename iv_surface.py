"""Point-in-time smile/term interpolation and paired historical surface changes.
Research approximation, not an arbitrage-free or fitted market surface.
"""
from bisect import bisect_left
from math import sqrt, log
from event_forecast import stamp, number

def _bracket(grid,x):
    if x < grid[0]-1e-12 or x > grid[-1]+1e-12: raise ValueError("surface extrapolation prohibited")
    x=max(grid[0],min(grid[-1],x))
    j=bisect_left(grid,x)
    if j==0 or grid[j]==x:return j,j,0.
    i=j-1
    return i,j,(x-grid[i])/(grid[j]-grid[i])

class Surface:
    """Rectangular side-specific log(K/spot) x calendar-day grid; interpolate total variance."""
    def __init__(self, record, *, symbol, observed_at, cutoff, max_age=0):
        self.symbol=symbol
        self.observed_at=stamp(record["observed_at"])
        self.available_at=stamp(record["available_at"])
        age=(observed_at-self.observed_at).total_seconds()
        if (record.get("symbol")!=symbol or not 0<=age<=max_age
            or not self.observed_at<=self.available_at<=cutoff
            or record.get("verified") is not True or record.get("rights_cleared") is not True
            or not record.get("source_id") or not record.get("fingerprint")
            or record.get("basis")!="LOG_SPOT_MONEYNESS_CALENDAR_DAYS_V1"):
            raise ValueError("surface identity, chronology, rights or basis")
        self.x=tuple(number(x) for x in record["log_moneyness"])
        self.t=tuple(number(t) for t in record["days"])
        if (not 3<=len(self.x)<=100 or not 2<=len(self.t)<=100
            or tuple(sorted(set(self.x)))!=self.x or tuple(sorted(set(self.t)))!=self.t
            or self.x[0]>=0 or self.x[-1]<=0 or self.t[0]<=0):
            raise ValueError("invalid surface axes")
        self.w={}
        for side in ("C","P"):
            grid=record["iv"][side]
            if len(grid)!=len(self.t) or any(len(row)!=len(self.x) for row in grid):
                raise ValueError("invalid surface shape")
            iv=[[number(v) for v in row] for row in grid]
            if any(not .03<=v<=3 for row in iv for v in row):raise ValueError("invalid surface IV")
            w=[[v*v*t/365 for v in row] for row,t in zip(iv,self.t)]
            # A useful diagnostic, NOT a proof of static no-arbitrage.
            if any(w[j+1][i]+1e-12<w[j][i] for j in range(len(self.t)-1) for i in range(len(self.x))):
                raise ValueError("decreasing total variance at grid node")
            self.w[side]=w

    def iv(self, side, x, days):
        x=number(x); days=number(days)
        a,b,u=_bracket(self.x,x); c,d,v=_bracket(self.t,days)
        w=self.w[side]
        lo=w[c][a]*(1-u)+w[c][b]*u
        hi=w[d][a]*(1-u)+w[d][b]*u
        return sqrt((lo*(1-v)+hi*v)*365/days)

def scenario_ivs(*, current, pairs, paths, side, strike, spot, future_spots,
                 entry_days, exit_days, quote_iv, max_residual=.05):
    """Sticky-moneyness baseline + matched analog's shape change at exit coordinates.
    Historical snapshots must have been validated against the same analog and horizon.
    """
    if len(paths)!=len(future_spots) or not paths:raise ValueError("path shape")
    residual=quote_iv-current.iv(side,log(strike/spot),entry_days)
    if abs(residual)>max_residual:raise ValueError("contract/surface IV discrepancy")
    result=[]
    for p,x in zip(paths,future_spots):
        before,after=pairs[p["event_id"]]
        m=log(strike/x)
        v=current.iv(side,m,exit_days)+after.iv(side,m,exit_days)-before.iv(side,m,exit_days)+residual
        if not .03<=v<=3:raise ValueError("scenario IV outside bounds")
        result.append(v)
    return result
