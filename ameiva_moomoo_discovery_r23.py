"""Bounded subscription discovery from an actual OpenD option chain, not trade selection."""
import os,re,math
from collections import Counter
from datetime import date,timedelta

def configured(env=None):
    env=os.environ if env is None else env
    if env.get("AMEIVA_MOOMOO_AUTO_DISCOVERY")!="1":return ()
    if env.get("AMEIVA_MOOMOO_EXISTING_RIGHTS")!="1" or env.get("AMEIVA_MOOMOO_CODES","").strip():
        raise ValueError("automatic discovery needs existing rights and no manual codes")
    symbols=tuple(sorted({s.strip().upper() for s in env.get("AMEIVA_MOOMOO_SYMBOLS","").split(",") if s.strip()}))
    if not 1<=len(symbols)<=2 or any(not re.fullmatch(r"[A-Z][A-Z0-9.]{0,5}",s) for s in symbols):
        raise ValueError("configure one or two US symbols")
    return symbols

def select(records,symbol,spot,day,per_side=4):
    """Pick nearest strikes solely for data coverage. No quotes or expiry are invented."""
    if isinstance(spot,bool) or not isinstance(spot,(int,float)) or not math.isfinite(spot) or spot<=0 or not 1<=per_side<=4:
        return []
    if len(records)>20000:raise ValueError("chain too large")
    counts=Counter(r.get("code") for r in records if isinstance(r,dict))
    groups={}
    for r in records:
        try:
            code=r["code"];expiry=date.fromisoformat(r["strike_time"]);side=r["option_type"];strike=float(r["strike_price"])
            if (not isinstance(code,str) or not re.fullmatch(r"US\.[A-Z0-9.]{1,40}",code) or counts[code]!=1
                or r["stock_owner"]!="US."+symbol or r["suspension"] is not False or side not in ("CALL","PUT")
                or not day<=expiry<=day+timedelta(days=14) or not math.isfinite(strike) or strike<=0):
                continue
            groups.setdefault(expiry,{}).setdefault(side,[]).append((abs(strike-spot),strike,code))
        except (KeyError,ValueError,TypeError,OverflowError):continue
    for expiry,sides in sorted(groups.items()):
        if set(sides)=={"CALL","PUT"}:
            return [row[2] for side in ("CALL","PUT") for row in sorted(sides[side])[:per_side]]
    return []

def discover(root,at,*,market_reader=None,context_factory=None):
    from ameiva_integrity import stamp,ET,session_class
    at=stamp(at);symbols=configured()
    if not symbols or session_class(at)!="REGULAR":return []
    if market_reader is None:
        from noesis_workspace import local_market
        market_reader=local_market
    rows=market_reader(root,at).get("rows",[])
    counts=Counter(r.get("ticker") for r in rows)
    spots={}
    for r in rows:
        try:
            sym=r["ticker"];spot=r["price"]
            if (sym in symbols and counts[sym]==1 and r["fresh"] is True and r["session_class"]=="REGULAR"
                and not isinstance(spot,bool) and math.isfinite(spot) and spot>0
                and 0<=(at-stamp(r["bar_end_at"])).total_seconds()<=120):
                spots[sym]=spot
        except (KeyError,ValueError,TypeError,OverflowError):continue
    if not spots:return []
    if context_factory is None:
        from moomoo import OpenQuoteContext
        context_factory=lambda:OpenQuoteContext(host="127.0.0.1",port=11111)
    day=at.astimezone(ET).date();q=context_factory();out=[]
    try:
        for sym,spot in sorted(spots.items()):
            ret,chain=q.get_option_chain("US."+sym,start=day.isoformat(),end=(day+timedelta(days=14)).isoformat())
            if ret!=0:raise RuntimeError("OpenD option chain unavailable")
            out.extend(select(chain.to_dict("records"),sym,spot,day))
    finally:q.close()
    counts=Counter(out)
    return [c for c in out if counts[c]==1]
