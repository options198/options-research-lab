"""Optional local Yahoo context capture. Descriptive only; never a training or execution feed."""
import json,math,statistics,os,time
from datetime import datetime,timezone,timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
from noesis_chart_intelligence import capture as capture_chart, CHART_SYMBOLS

UNIVERSE="SPY QQQ IWM DIA SMH SOXX XLK NVDA AMD MU TSLA AAPL MSFT AMZN META GOOGL AVGO ARM ORCL CRM PANW QCOM CRWV IREN CIFR WULF SNDK INTC".split()
BENCHMARK={s:"SMH" for s in "NVDA AMD MU AVGO ARM QCOM".split()}
BENCHMARK.update({"SPY":"QQQ","QQQ":"SPY","IWM":"SPY","DIA":"SPY","SMH":"QQQ","SOXX":"QQQ","XLK":"QQQ"})
HORIZONS=(5,20,60,252)
def utc(value):
    if isinstance(value,(int,float)) and not isinstance(value,bool):
        return datetime.fromtimestamp(value,timezone.utc)
    t=datetime.fromisoformat(str(value).replace("Z","+00:00"))
    if t.utcoffset() is None:raise ValueError("timezone required")
    return t.astimezone(timezone.utc)
def daily_rows(frame,at):
    # Exclude the entire current NY day, even after close: conservative.
    cutoff=at.astimezone(ZoneInfo("America/New_York")).date()
    out={}
    for index,row in frame.iterrows():
        d=index.date()
        if d>=cutoff:continue
        try:
            c,o=float(row["Close"]),float(row["Open"])
            if not all(math.isfinite(v) and v>0 for v in (c,o)):continue
            key=d.isoformat()
            if key in out:raise ValueError("duplicate session")
            out[key]={"close":c,"open":o}
        except (TypeError,KeyError):continue
    return dict(sorted(out.items()))
def metrics(rows,benchmark):
    dates=sorted(rows);c=[rows[d]["close"] for d in dates]
    ret={str(n):100*(c[-1]/c[-1-n]-1) if len(c)>n else None for n in HORIZONS}
    r=[math.log(b/a) for a,b in zip(c,c[1:])]
    rv=100*statistics.stdev(r[-20:])*math.sqrt(252) if len(r)>=20 else None
    gaps=[100*(rows[b]["open"]/rows[a]["close"]-1) for a,b in zip(dates,dates[1:])][-60:]
    common=sorted(set(rows)&set(benchmark))[-61:]
    corr=beta=None
    if len(common)>=41:
        x=[math.log(benchmark[b]["close"]/benchmark[a]["close"]) for a,b in zip(common,common[1:])]
        y=[math.log(rows[b]["close"]/rows[a]["close"]) for a,b in zip(common,common[1:])]
        if statistics.variance(x)>0:
            beta=statistics.covariance(x,y)/statistics.variance(x)
            if statistics.variance(y)>0:corr=statistics.correlation(x,y)
    rel={}
    bd=sorted(benchmark)
    for n in HORIZONS:
        # Require identical endpoints AND complete matching observation dates.
        if len(dates)>n and len(bd)>n and dates[-n-1:]==bd[-n-1:]:
            rel[str(n)]=ret[str(n)]-100*(benchmark[bd[-1]]["close"]/benchmark[bd[-n-1]]["close"]-1)
        else:rel[str(n)]=None
    return {"last_session":dates[-1] if dates else None,"observations":len(dates),
            "returns_pct":ret,"relative_returns_pp":rel,"close_vol_20_pct":rv,
            "median_abs_gap_60_pct":statistics.median(map(abs,gaps)) if gaps else None,
            "correlation":corr,"beta":beta,"matched_return_count":max(0,len(common)-1),
            "basis":"vendor-adjusted daily observations; session completeness and historical vintages not verified"}
def headlines(items,at):
    out=[];seen=set()
    for raw in items:
        if not isinstance(raw,dict):continue
        x=raw.get("content") or raw
        if not isinstance(x,dict):continue
        try:
            t=utc(x.get("pubDate") or x.get("providerPublishTime"))
            if not at-timedelta(days=7)<=t<=at:continue
            title=x.get("title")
            if not isinstance(title,str) or not title.strip():continue
            provider=x.get("provider")
            publisher=provider.get("displayName") if isinstance(provider,dict) else x.get("publisher")
            url=x.get("canonicalUrl") or x.get("clickThroughUrl") or x.get("link")
            if isinstance(url,dict):url=url.get("url")
            if not isinstance(url,str) or not url.startswith("https://"):url=None
            key=(title,t.isoformat())
            if key in seen:continue
            seen.add(key)
            out.append({"headline":title[:400],"publisher":str(publisher or "Unknown")[:120],
                        "published_at":t.isoformat(),"url":url,"status":"UNVERIFIED_VENDOR_METADATA"})
        except (ValueError,TypeError,OverflowError,OSError):continue
    return sorted(out,key=lambda r:r["published_at"],reverse=True)
def collect(root,*,symbols=UNIVERSE,provider=None,news=True):
    if provider is None:
        import yfinance as yf
        provider=yf.Ticker
    symbols=list(dict.fromkeys(symbols))
    if not symbols or len(symbols)>40 or any(s not in UNIVERSE for s in symbols):
        raise ValueError("unsupported context universe")
    from astronaut_horizons import levels
    started=datetime.now(timezone.utc)
    prices={};errors={};news_items={};tickers={};charts={}
    for s in symbols:
        try:
            t=provider(s);tickers[s]=t
            prices[s]=daily_rows(t.history(period="2y",interval="1d",auto_adjust=True,timeout=10),started)
        except Exception as exc:errors[s]="history:"+type(exc).__name__
    if news:
        for s in symbols:
            try:
                if s not in tickers:continue
                raw=tickers[s].get_news(count=8)
                news_items[s]=headlines(raw,datetime.now(timezone.utc))
            except Exception as exc:errors[s]=errors.get(s,"")+" news:"+type(exc).__name__
    for s in CHART_SYMBOLS:
        if s in tickers:
            try:charts[s]=capture_chart(tickers[s])
            except Exception as exc:charts[s]={"status":"PASS","reason":type(exc).__name__,"bars":[],"execution_authorized":False}
    result={"charts":charts,"source":"Yahoo via yfinance; private research only","captured_at":datetime.now(timezone.utc).isoformat(),
            "started_at":started.isoformat(),"status":"DESCRIPTIVE_UNVERIFIED","errors":errors,
            "independent_validation":False,"training_authorized":False,"execution_authorized":False,
            "symbols":{s:dict(metrics(rows,prices.get(BENCHMARK.get(s,"QQQ"),{})),
                               horizon_levels=levels(rows,started),benchmark=BENCHMARK.get(s,"QQQ"),headlines=news_items.get(s,[]))
                       for s,rows in prices.items() if rows}}
    # Unique snapshots preserve history; atomically expose latest only after full write.
    root=Path(root);root.mkdir(parents=True,exist_ok=True)
    stamp=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
    path=root/("noesis_context_"+stamp+".json")
    tmp=root/("."+path.name+".tmp")
    with tmp.open("x",encoding="utf-8") as f:json.dump(result,f,allow_nan=False)
    os.replace(tmp,path)
    return path
def read_context(root,at):
    try:
        files=sorted(Path(root).glob("noesis_context_*.json"),reverse=True)
        if not files:return {"status":"MISSING_CONTEXT","symbols":{}}
        with files[0].open(encoding="utf-8") as f:r=json.load(f)
        sec=(at-utc(r["captured_at"])).total_seconds()
        if sec<0:raise ValueError("future capture")
        return dict(r,age_seconds=round(sec),status="DESCRIPTIVE_UNVERIFIED" if sec<=1800 else "STALE_CONTEXT",
                    training_authorized=False,execution_authorized=False)
    except (OSError,ValueError,KeyError,TypeError):return {"status":"UNREADABLE_CONTEXT","symbols":{}}
def worker(root,stop,*,interval=900,symbols=UNIVERSE):
    if interval<900:raise ValueError("minimum 15-minute context cycle")
    while not stop.is_set():
        try:print("NOESIS context saved:",collect(root,symbols=symbols),flush=True)
        except Exception as exc:print("NOESIS context unavailable:",type(exc).__name__,flush=True)
        if stop.wait(interval):break
if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser()
    p.add_argument("--root",default=os.environ.get("USERPROFILE",str(Path.home())))
    p.add_argument("--no-news",action="store_true")
    a=p.parse_args()
    print(collect(a.root,news=not a.no_news))
