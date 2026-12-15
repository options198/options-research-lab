"""Independent level-event research primitives, not replication of any trader.
One-minute underlying bars, completed regular session only. No options fills.
All level definitions frozen before session opening; no future pivots.
"""
from datetime import datetime,timedelta,timezone
from math import isfinite
from session_clock import EquitySessionClock

def ts(x):
    t=datetime.fromisoformat(x.replace("Z","+00:00")) if isinstance(x,str) else x
    if not isinstance(t,datetime) or t.utcoffset() is None:raise ValueError("aware timestamp")
    return t.astimezone(timezone.utc)

def num(x):
    if type(x) not in (int,float) or not isfinite(x):raise ValueError("finite numeric")
    return float(x)

def verified(r):
    if r.get("verified") is not True or r.get("rights_cleared") is not True or not r.get("source_id") or not r.get("fingerprint"):
        raise ValueError("source gate")

def level_events(bars,levels,*,symbol,session,decision_at,buffer_bps=5,clock=None):
    """Enumerate known first touches and close-confirmed transitions.
    All bars from regular open to latest completed minute required. Ambiguous
    same-bar ordering is never inferred. Levels carry explicit support/resistance
    roles, pre-session availability, and independent source identity.
    """
    clock=clock or EquitySessionClock();cal=clock.calendar;at=ts(decision_at)
    if not cal.is_session(session):raise ValueError("session")
    start=cal.session_open(session).to_pydatetime();end=cal.session_close(session).to_pydatetime()
    if not start<at<=end:raise ValueError("decision outside session")
    bps=num(buffer_bps)
    if not 0<bps<=100:raise ValueError("buffer")
    bars=list(bars);levels=list(levels)
    count=int((at-start).total_seconds()//60)
    if not bars or len(bars)!=count:raise ValueError("incomplete minute grid")
    source=None;previous=None;parsed=[]
    for i,r in enumerate(bars):
        verified(r);q=ts(r["end_at"])
        if r.get("symbol")!=symbol or q!=start+timedelta(minutes=i+1) or not q<=ts(r["available_at"])<=at:raise ValueError("bar chronology or identity")
        if source is None:source=r["source_id"]
        if r["source_id"]!=source:raise ValueError("mixed price source")
        o,h,l,c,v=map(num,(r["open"],r["high"],r["low"],r["close"],r["volume"]))
        if min(o,h,l,c)<=0 or l>min(o,c) or h<max(o,c) or v<0:raise ValueError("invalid OHLCV")
        parsed.append((q,o,h,l,c))
    results=[];seen=set()
    for r in levels:
        verified(r);p=num(r["price"]);role=r["role"];ident=r["id"]
        if not ident or ident in seen or r.get("symbol")!=symbol or p<=0 or role not in ("support","resistance") or not ts(r["observed_at"])<=ts(r["available_at"])<start:
            raise ValueError("invalid or late level")
        seen.add(ident);direction=1 if role=="resistance" else -1
        boundary=p*bps/10000
        touch=None;breakout=None;failure=None;rejection=None;gap=False
        for q,o,h,l,c in parsed:
            # Opening beyond a level is not a known first-touch trade.
            if touch is None and breakout is None and direction*(o-p)>boundary:
                gap=True;break
            if touch is None and l<=p<=h:touch=q
            if touch is None:continue
            # A close beyond buffer confirms only at bar completion.
            if breakout is None and direction*(c-p)>boundary:
                breakout=q
            elif breakout is not None and q>breakout and direction*(c-p)<-boundary:
                failure=q;break
            elif breakout is None and direction*(c-p)<-boundary and q>touch and rejection is None:
                rejection=q
        state=("OPEN_OR_GAP_THROUGH" if gap else "FAILED_BREAKOUT" if failure else "BREAKOUT_CONFIRMED" if breakout else "REJECTION_CONFIRMED" if rejection else "TOUCH_UNCONFIRMED" if touch else "UNTOUCHED")
        fmt=lambda x:x.isoformat() if x else None
        results.append(dict(id=ident,role=role,price=p,state=state,first_touch_end=fmt(touch),breakout_end=fmt(breakout),rejection_end=fmt(rejection),failure_end=fmt(failure)))
    return dict(symbol=symbol,session=session,decision_at=at.isoformat(),levels=results,
                intrabar_order_known=False,calibrated=False,promotion_authorized=False,live_authorized=False)
