"""Background next-session brief; descriptive only, based on captured data."""
from datetime import datetime,timezone,timedelta
from pathlib import Path
import json,hashlib,tempfile,os
from ameiva_integrity import ET,session_bounds,stamp
from ameiva_overnight_r25 import next_open,watchlist,phase

def now():return datetime.now(timezone.utc)
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
def write(root,name,result):
    root=Path(root);root.mkdir(parents=True,exist_ok=True);temp=None
    try:
        with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=root,delete=False) as f:
            temp=Path(f.name);json.dump({"payload":result,"sha256":digest(result)},f,allow_nan=False)
        os.replace(temp,root/name)
    finally:
        if temp:temp.unlink(missing_ok=True)
def read(root,at):
    base={"status":"NOT_COLLECTED","rows":[],"decision":"PASS","execution_authorized":False}
    try:
        p=Path(root)/"ameiva_session_prep_r25.json"
        if p.stat().st_size>500000:raise ValueError("size")
        doc=json.loads(p.read_text(encoding="utf-8"));x=doc["payload"]
        if doc["sha256"]!=digest(x) or x["decision"]!="PASS" or x["execution_authorized"] is not False:raise ValueError("invalid")
        age=(at-stamp(x["asof"])).total_seconds()
        if age<0:raise ValueError("future")
        return dict(x,age_seconds=age,status=x["status"] if age<=900 else "STALE_BRIEF")
    except (OSError,ValueError,KeyError,TypeError):return base

def last_completed_session(at,bounds=session_bounds):
    day=at.astimezone(ET).date()
    for i in range(10):
        d=day-timedelta(days=i);b=bounds(d)
        if b and b[1]<=at:return d.isoformat()
    return None

def row(symbol,chart,daily,at,reference_session):
    bars=chart.get("bars",[])
    last=bars[-1] if bars else {}
    ref=next((x for x in reversed(daily.get("bars",[])) if x["session"]==reference_session),None)
    move=None
    if last and ref and stamp(last["at"])>=stamp(ref["end_at"]):
        move=100*(last["close"]/ref["close"]-1)
    age=(at-stamp(last["at"])).total_seconds() if last else None
    return {"symbol":symbol,"source":chart.get("source"),"status":chart.get("status"),
            "last_price":last.get("close"),"bar_at":last.get("at"),"bar_phase":last.get("phase"),
            "bar_age_seconds":age,"recent_observation":age is not None and 0<=age<=900,
            "reference_close":ref["close"] if ref else None,"reference_session":reference_session if ref else None,
            "since_close_pct":move,"overnight_bars":chart.get("overnight_bars",0),
            "relative_vs_spy_pp":None}
def cycle(root,ticker_service,at=None,symbols=None):
    at=at or now();symbols=watchlist() if symbols is None else symbols
    # Capture each independently and preserve its actual vendor as-of.
    rows=[];ref=last_completed_session(at);opening=next_open(at)
    for s in symbols:
        c=ticker_service.chart(s,"24H",at)
        daily=ticker_service.chart(s,"1Y",at)
        rows.append(row(s,c,daily,at,ref))
    spy=next((x for x in rows if x["symbol"]=="SPY"),None)
    for r in rows:
        if spy and r["bar_at"]==spy["bar_at"] and r["reference_session"]==spy["reference_session"] and r["since_close_pct"] is not None and spy["since_close_pct"] is not None:
            r["relative_vs_spy_pp"]=r["since_close_pct"]-spy["since_close_pct"]
    result={"status":"DESCRIPTIVE_BRIEF","asof":at.isoformat(),"clock_phase":phase(at),
            "next_regular_open_at":opening.isoformat() if opening else None,
            "reference_session":ref,"rows":rows,"decision":"PASS","execution_authorized":False,
            "checks":["Compare overnight and premarket price action against the last completed regular-session close.",
                      "Verify news publication time, source, issuer relevance and consensus separately.",
                      "At the next open, recheck price direction, volume, option quotes, spreads and model evidence.",
                      "No opening price, probability, option premium or execution is inferred from overnight observations."]}
    write(root,"ameiva_session_prep_r25.json",result)
    return {"status":"DESCRIPTIVE_BRIEF","symbols":len(rows),"recent_observations":sum(x["recent_observation"] for x in rows),"overnight_coverage_symbols":sum(x["overnight_bars"]>0 for x in rows),"next_regular_open_at":result["next_regular_open_at"]}

