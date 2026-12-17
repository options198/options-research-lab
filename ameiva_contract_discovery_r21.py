"""R21 bounded contract discovery from actual local snapshot observations.

Discovery selects subscription identities only, not contracts to trade.
No quote timestamp or entitlement is inferred from a CSV.
"""
from datetime import timedelta
from collections import Counter
from math import isfinite
from ameiva_integrity import stamp,ET
from ameiva_snapshot_adapter import identity

def discover(market,contracts,at,symbols,*,max_per_symbol=8):
    at=stamp(at)
    if not 1<=max_per_symbol<=12 or not 1<=len(symbols)<=4 or len(set(symbols))!=len(symbols):raise ValueError("bounded discovery configuration")
    counts=Counter(r.get("ticker") for r in market.get("rows",[]))
    spots={}
    for r in market.get("rows",[]):
        try:
            sym=r["ticker"];p=r["price"]
            if sym not in symbols or counts[sym]!=1 or r.get("fresh") is not True or r.get("session_class")!="REGULAR":continue
            if not 0<=(at-stamp(r["bar_end_at"])).total_seconds()<=120 or isinstance(p,bool) or not isfinite(p) or p<=0:continue
            spots[sym]=p
        except (ValueError,KeyError,TypeError,OverflowError):continue
    # A stale quote may identify a contract, but never qualify it for a forecast or execution.
    day=at.astimezone(ET).date();limit=(day+timedelta(days=14)).isoformat()
    rows=contracts.get("rows",[]);ids=Counter(r.get("contract_id") for r in rows)
    selected=[]
    for sym in sorted(spots):
        candidates=[]
        for r in rows:
            try:
                cid=r["contract_id"]
                if ids[cid]!=1 or r.get("ticker")!=sym or r.get("quote_source")!="alpaca_opra_requested":continue
                root,ex,side,k=identity(cid)
                if root!=sym or ex!=r["expiry"] or side!=r["side"] or k!=r["strike"] or not day.isoformat()<=ex<=limit or k<=0:continue
                cap=stamp(r["captured_at"])
                if not 0<=(at-cap).total_seconds()<=1200:continue
                # Discovery uses actual identities, not synthetic OCC generation.
                candidates.append((ex,abs(k/spots[sym]-1),cid,side))
            except (ValueError,TypeError,KeyError,OverflowError):continue
        # Balance sides instead of filling the entire quota with calls or puts.
        for side in ("C","P"):
            selected.extend(c[2] for c in sorted(candidates) if c[3]==side and c[1]<=.15)
            # Per-side truncation is applied below, without altering other issuers.
        current=[cid for cid in selected if identity(cid)[0]==sym]
        selected=[cid for cid in selected if identity(cid)[0]!=sym]
        for side in ("C","P"):
            selected.extend([cid for cid in current if identity(cid)[2]==side][:max_per_symbol//2])
    return sorted(set(selected))

def from_local(root,at,symbols):
    from noesis_workspace import local_market,local_contracts
    from pathlib import Path
    return discover(local_market(Path(root),at),local_contracts(Path(root),at),at,symbols)
