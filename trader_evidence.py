"""Research evidence gate; never authorizes trading."""
from datetime import datetime
from math import isfinite

def timestamp(value):
    try:
        t=datetime.fromisoformat(value.replace("Z","+00:00"))
        return t if t.utcoffset() is not None else None
    except (AttributeError,ValueError,TypeError):
        return None

def evaluate_claim(record):
    """Return reason codes; quote-replay eligibility is not proof of actual fills."""
    reasons=[]
    for key in ("contract_id","source_url","quote_source","quote_fingerprint","entry_rule","exit_rule"):
        if not isinstance(record.get(key),str) or not record[key].strip():
            reasons.append("missing_"+key)
    times=[timestamp(record.get(k)) for k in ("published_at","captured_at","entry_at","exit_at")]
    if any(t is None for t in times):
        reasons.append("missing_or_naive_timestamp")
    elif not times[0]<=times[1]<=times[2]<times[3]:
        reasons.append("noncausal_timing")
    if record.get("quote_verified") is not True:
        reasons.append("unverified_quotes")
    if record.get("rights_cleared") is not True:
        reasons.append("rights_unverified")
    if record.get("retrospective") is not False:
        reasons.append("retrospective_or_unknown")
    return {"replay_eligible":not reasons,"reasons":reasons,"actual_fill_verified":False,"live_authorized":False}

def net_long_option_pnl(ask,bid,fee=.65,slippage=.01):
    values=(ask,bid,fee,slippage)
    if any(not isfinite(x) or x<0 for x in values) or ask<=0:
        raise ValueError("invalid quote or cost")
    return 100*(max(0,bid-slippage)-ask-slippage)-2*fee
