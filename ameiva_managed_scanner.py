"""Managed vendor minute scanner. Descriptive private research, never execution data."""
import csv,math,os,tempfile,re
from datetime import datetime,timezone,timedelta
from pathlib import Path
from ameiva_integrity import stamp,session_bounds,session_class,ET
GROUPS={
 "MARKET":"SPY QQQ IWM DIA SMH SOXX XLK",
 "MAG7":"AAPL MSFT AMZN GOOGL META TSLA",
 "SEMIS":"NVDA AMD MU AVGO ARM QCOM INTC SNDK MRVL ON TXN",
 "SEMI_EQUIPMENT":"AMAT LRCX KLAC ASML",
 "AI_INFRA":"CRWV IREN CIFR WULF NBIS VRT DELL SMCI HPE",
 "TECH":"ORCL CRM PANW PLTR NOW SNOW NET DDOG CRWD ADBE",
}
UNIVERSE={s:g for g,items in GROUPS.items() for s in items.split()}
FIELDS=("Ticker","Sector","Price","Change_%","Bar_Time_CT","VWAP_Est","5m_%","15m_%","OR_High","OR_Low","Signal","Gap_%","Intraday_%")

def discover_universe(root):
    """Retain core benchmarks, add bounded equity symbols from existing scanner inventory."""
    result=dict(UNIVERSE)
    allowed={"MAG7","SEMIS","SEMI_EQUIPMENT","AI_INFRA","TECH"}
    for name in ("ameiva_latest_scan.csv","noesis_latest_scan.csv"):
        try:
            p=Path(root)/name;before=p.stat()
            if before.st_size>512_000:continue
            with p.open(encoding="utf-8-sig",newline="") as f:rows=list(csv.DictReader(f))
            after=p.stat()
            if (before.st_size,before.st_mtime_ns)!=(after.st_size,after.st_mtime_ns):continue
            candidates={}
            for r in rows:
                sym=r.get("Ticker","");sector=r.get("Sector","")
                if sym in UNIVERSE or not re.fullmatch(r"[A-Z][A-Z0-9]{0,5}",sym) or sector not in allowed:continue
                candidates.setdefault(sym,set()).add(sector)
            for sym,sectors in sorted(candidates.items()):
                if len(result)>=len(UNIVERSE)+20:break
                if len(sectors)==1:result[sym]=next(iter(sectors))
            break
        except (OSError,UnicodeError,csv.Error):continue
    return result

def normalize(frame,at):
    at=stamp(at);out={}
    for idx,r in frame.iterrows():
        try:
            t=stamp(idx);end=t+timedelta(minutes=1)
            if end>at or t.second or t.microsecond or session_class(t,60)!="REGULAR":continue
            vals=tuple(float(r[k]) for k in ("Open","High","Low","Close","Volume"))
            o,h,l,c,v=vals
            if not all(map(math.isfinite,vals)) or not 0<l<=min(o,c)<=max(o,c)<=h or v<0:continue
        except (ValueError,TypeError,KeyError,OverflowError):continue
        if t in out:raise ValueError("duplicate minute")
        out[t]=vals
    return out

def row(symbol,bars,at,sector=None):
    at=stamp(at)
    if session_class(at)!="REGULAR":return None
    day=at.astimezone(ET).date();opened,_=session_bounds(day)
    today=sorted(t for t in bars if t.astimezone(ET).date()==day)
    if not today:return None
    end=today[-1];age=(at-end-timedelta(minutes=1)).total_seconds()
    if not 0<=age<=120:return None
    older=[t for t in bars if t<opened]
    if not older:return None
    prev=max(older);prev_bounds=session_bounds(prev.astimezone(ET).date())
    from ameiva_integrity import calendar
    prior=calendar().previous_session(day.isoformat()).date()
    if prev.astimezone(ET).date()!=prior or prev+timedelta(minutes=1)!=prev_bounds[1]:return None
    p=bars[end][3];pc=bars[prev][3]
    contiguous=today[0]==opened and all(b-a==timedelta(minutes=1) for a,b in zip(today,today[1:]))
    volume=sum(bars[t][4] for t in today)
    vwap=sum((bars[t][1]+bars[t][2]+bars[t][3])/3*bars[t][4] for t in today)/volume if contiguous and volume>0 else None
    def mom(n):
        t=end-timedelta(minutes=n)
        return 100*(p/bars[t][3]-1) if t>=opened and all(t+timedelta(minutes=i) in bars for i in range(n+1)) else None
    opening=today[:15] if contiguous and len(today)>=15 else []
    return dict(zip(FIELDS,(symbol,sector or UNIVERSE[symbol],p,100*(p/pc-1),end.isoformat(),vwap,mom(5),mom(15),
                            max(bars[t][1] for t in opening) if opening else None,
                            min(bars[t][2] for t in opening) if opening else None,"PASS",
                            100*(bars[opened][0]/pc-1) if opened in bars else None,
                            100*(p/bars[opened][0]-1) if opened in bars else None)))

def collect(root,provider=None,now=lambda:datetime.now(timezone.utc)):
    """Batch vendor read. Publish only currently usable rows, never overwrite external scanner."""
    at=now()
    if session_class(at)!="REGULAR":return {"status":"OUTSIDE_REGULAR_SESSION","rows":0}
    if provider is None:
        import yfinance as yf
        def provider(symbols):
            frame=yf.download(list(symbols),period="5d",interval="1m",auto_adjust=False,prepost=False,group_by="ticker",threads=True,progress=False,timeout=10)
            return {s:frame[s] for s in symbols if s in frame.columns.get_level_values(0)}
    universe=discover_universe(root)
    frames=provider(tuple(universe));at=now();rows=[];errors={};normalized={}
    for sym,frame in frames.items():
        if sym not in universe:continue
        try:
            normalized[sym]=normalize(frame,at)
            r=row(sym,normalized[sym],at,sector=universe[sym])
            if r:rows.append(r)
        except (ValueError,TypeError,KeyError,OverflowError) as e:errors[sym]=type(e).__name__
    # Descriptive screens only, with exactly aligned benchmark observations.
    by={r["Ticker"]:r for r in rows}
    for r in rows:
        if r["Sector"]=="MARKET":continue
        b=by.get("SMH" if r["Sector"] in ("SEMIS","SEMI_EQUIPMENT") else "QQQ")
        if not b or b["Bar_Time_CT"]!=r["Bar_Time_CT"]:continue
        vals=[r[k] for k in ("VWAP_Est","5m_%","15m_%","OR_High","OR_Low")]
        if any(v is None for v in vals):continue
        v,m5,m15,hi,lo=vals;p=r["Price"];relative=r["Change_%"]-b["Change_%"]
        if p>max(v,hi) and min(m5,m15,relative)>0:r["Signal"]="BULLISH_WATCH"
        elif p<min(v,lo) and max(m5,m15,relative)<0:r["Signal"]="BEARISH_WATCH"
    root=Path(root);root.mkdir(parents=True,exist_ok=True)
    path=root/"ameiva_managed_scan.csv"
    with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",newline="",dir=root,delete=False) as f:
        tmp=Path(f.name);w=csv.DictWriter(f,fieldnames=FIELDS);w.writeheader();w.writerows(rows)
    try:os.replace(tmp,path)
    finally:tmp.unlink(missing_ok=True)
    from ameiva_shadow_r14 import capture
    shadow=capture(root,rows,normalized,now())
    return dict(status="DESCRIPTIVE_UNVERIFIED" if rows else "NO_USABLE_BARS",rows=len(rows),universe=len(universe),errors=errors,authenticated=False,shadow=shadow)
