"""Separate cross-asset vendor context; no equity calendar or overnight quote inference."""
from datetime import datetime,timezone,timedelta
from math import isfinite
from pathlib import Path
import json
from ameiva_session_prep_r25 import write,digest
from ameiva_integrity import stamp

PROXIES={"ES=F":"S&P 500 futures","NQ=F":"Nasdaq 100 futures","CL=F":"WTI crude futures",
         "GC=F":"Gold futures","DX-Y.NYB":"US dollar index","^N225":"Nikkei 225",
         "^HSI":"Hang Seng","^STOXX50E":"Euro Stoxx 50"}
def vendor(code):
    import yfinance as yf
    return yf.Ticker(code).history(period="5d",interval="5m",auto_adjust=False,prepost=True,timeout=8)
def analyze(frame,at):
    points={};conflicts=set()
    for t,r in frame.iterrows():
        try:
            if t.utcoffset() is None:continue
            t=stamp(t.to_pydatetime() if hasattr(t,"to_pydatetime") else t)
            if t+timedelta(minutes=5)>at:continue
            close=float(r["Close"])
            if not isfinite(close) or close<=0:continue
            if t in points and points[t]!=close:conflicts.add(t)
            points[t]=close
        except (ValueError,TypeError,KeyError,OverflowError,AttributeError):continue
    rows=sorted((t,v) for t,v in points.items() if t not in conflicts)
    if not rows:return {"status":"NO_COMPLETED_BARS"}
    t,v=rows[-1];age=(at-t).total_seconds()
    out={"status":"REPORTED_VENDOR_BARS","last":v,"bar_at":t.isoformat(),"age_seconds":age}
    for label,delta in (("one_hour_pct",timedelta(hours=1)),("twenty_four_hour_pct",timedelta(hours=24))):
        target=t-delta
        candidates=[(d,p) for d,p in rows if target-timedelta(minutes=10)<=d<=target]
        if candidates:
            a,p=candidates[-1];out[label]=100*(v/p-1);out[label+"_reference_at"]=a.isoformat()
        else:out[label]=None
    return out
def cycle(root,provider=vendor,clock=lambda:datetime.now(timezone.utc)):
    start=clock();rows=[]
    for symbol,name in PROXIES.items():
        try:r=analyze(provider(symbol),clock())
        except Exception as exc:r={"status":"UNAVAILABLE","error":type(exc).__name__}
        rows.append(dict(r,symbol=symbol,name=name,source="Yahoo Finance via yfinance"))
    at=clock();result={"status":"PARTIAL_VENDOR_CONTEXT","asof":at.isoformat(),"started_at":start.isoformat(),"rows":rows,
                       "decision":"PASS","execution_authorized":False,"limitation":"Provider bars may be delayed, closed or missing. Instrument-specific market sessions and futures rolls are not independently audited."}
    write(root,"ameiva_global_tape_r25.json",result)
    return {"status":result["status"],"observed":sum(r["status"]=="REPORTED_VENDOR_BARS" for r in rows)}
def read(root,at):
    base={"status":"NOT_COLLECTED","rows":[],"decision":"PASS"}
    try:
        path=Path(root)/"ameiva_global_tape_r25.json"
        if path.stat().st_size>200000:raise ValueError("size")
        x=json.loads(path.read_text(encoding="utf-8"));p=x["payload"]
        if x["sha256"]!=digest(p) or p["decision"]!="PASS" or p["execution_authorized"] is not False:raise ValueError("integrity")
        age=(at-stamp(p["asof"])).total_seconds()
        if age<0:raise ValueError("future")
        return dict(p,status=p["status"] if age<=900 else "STALE_VENDOR_CONTEXT")
    except (OSError,ValueError,TypeError,KeyError):return base
