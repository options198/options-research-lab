"""Point-in-time setup fingerprints; research hypotheses only, not trained on social posts."""
from datetime import datetime,timedelta
from math import isfinite

MARKET_KEYS=("spot","vwap","opening_high","opening_low","m5_pct","m15_pct","relative_5m_pp","relative_15m_pp","gap_pct")
EVENT_KEYS=("surprise_signed","fair_value_gap_pct")
INDEX_KEYS=("breadth_fraction_up","volatility_change_pct")

def dt(x):
    t=datetime.fromisoformat(x.replace("Z","+00:00"))
    if t.tzinfo is None or t.utcoffset() is None: raise ValueError("aware timestamps required")
    return t

def fingerprint(snapshot):
    """Input facts each have value, available_at, verified=True, and source string.
    Verification attestations must originate in the existing canonical gateway, not user claims.
    No probabilities, target prices or orders. Thresholds are versioned research definitions only.
    """
    if not isinstance(snapshot,dict):
        return {"status":"WAIT_DATA","missing":["snapshot_object"],"setup_hypotheses":[],
                "decision":"PASS","execution_authorized":False,"probability":None,"expected_value":None}
    base={"symbol":snapshot.get("symbol"),"status":"WAIT_DATA","setup_hypotheses":[],
          "missing":[],"decision":"PASS","execution_authorized":False,
          "probability":None,"expected_value":None,"version":"outlier-fingerprint-r2"}
    try:
        asof=dt(snapshot["asof"])
    except (KeyError,ValueError,TypeError,AttributeError):
        base["missing"]=["valid_asof"];return base
    if snapshot.get("session_validated") is not True or snapshot.get("session")!="REGULAR":
        base["missing"].append("validated_regular_session")
    if snapshot.get("benchmark_aligned") is not True:
        base["missing"].append("aligned_benchmark")
    if not isinstance(snapshot.get("symbol"),str) or not snapshot["symbol"]:
        base["missing"].append("symbol")
    def get(key,max_age):
        facts=snapshot.get("facts",{})
        if not isinstance(facts,dict):return None
        f=facts.get(key,{})
        if not isinstance(f,dict):return None
        try:
            value=f["value"]; age=asof-dt(f["available_at"])
            if isinstance(value,bool) or not isinstance(value,(int,float)) or not isfinite(value):
                raise ValueError()
            if not timedelta(0)<=age<=max_age or f.get("verified") is not True or not f.get("source"):
                raise ValueError()
            return value
        except (KeyError,ValueError,TypeError,AttributeError):
            return None
    m={k:get(k,timedelta(minutes=5)) for k in MARKET_KEYS}
    base["missing"] += [k for k,v in m.items() if v is None]
    if base["missing"]:return base
    spot,vwap,hi,lo=(m[k] for k in MARKET_KEYS[:4])
    if not 0<lo<=hi or min(spot,vwap)<=0:
        base["missing"].append("valid_market_levels");return base
    up=spot>max(vwap,hi) and all(m[k]>0 for k in MARKET_KEYS[4:8])
    down=spot<min(vwap,lo) and all(m[k]<0 for k in MARKET_KEYS[4:8])
    if up:base["setup_hypotheses"].append("BULLISH_CONTINUATION")
    if down:base["setup_hypotheses"].append("BEARISH_CONTINUATION")
    if up and m["gap_pct"]<0:base["setup_hypotheses"].append("GAP_WEAKNESS_RECOVERING")
    if down and m["gap_pct"]>0:base["setup_hypotheses"].append("GAP_STRENGTH_FADING")
    e={k:get(k,timedelta(hours=24)) for k in EVENT_KEYS}
    if any(v is None for v in e.values()):
        base["missing"] += ["event:"+k for k,v in e.items() if v is None]
    else:
        if up and all(v>0 for v in e.values()):base["setup_hypotheses"].append("POSITIVE_SURPRISE_REPRICING")
        if down and all(v<0 for v in e.values()):base["setup_hypotheses"].append("NEGATIVE_SURPRISE_REPRICING")
    if base["symbol"] in ("SPX","SPXW","SPY","NDX","QQQ"):
        i={k:get(k,timedelta(minutes=5)) for k in INDEX_KEYS}
        if any(v is None for v in i.values()):
            base["missing"] += ["index:"+k for k,v in i.items() if v is None]
        elif not 0<=i["breadth_fraction_up"]<=1:
            base["missing"].append("invalid_breadth")
        elif down and i["breadth_fraction_up"]<.35 and i["volatility_change_pct"]>0:
            base["setup_hypotheses"].append("INDEX_DOWNSIDE_BREADTH_VOLATILITY")
    base["status"]="DESCRIPTIVE_WATCH_ONLY" if base["setup_hypotheses"] else "NO_MATCH"
    base["contract_stage"]="WAIT_FOR_VERIFIED_FULL_CHAIN_AND_CANONICAL_EV"
    return base
