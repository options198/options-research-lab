"""No-fee private research cache. Daily facts remain separate from live price/option gates."""
from datetime import datetime, timezone, timedelta
from pathlib import Path
from math import isfinite
from hashlib import sha256
import json, os, tempfile, re, time
from statistics import mean, stdev
from ameiva_managed_scanner import UNIVERSE
from ameiva_integrity import calendar, stamp, ET, session_class
from ameiva_session_prep_r25 import last_completed_session
from noesis_market_context import BENCHMARK, metrics, headlines
from ameiva_ticker_r24 import evidence

CORE=("SPY","QQQ","SMH","NVDA","MU","TSLA","CRWV","AMD","IWM","AVGO")
SYMBOLS=tuple(dict.fromkeys((*CORE,*UNIVERSE)))
def now():return datetime.now(timezone.utc)
def expected(at):
    # Give the vendor 30 minutes after a session closes to finalize daily bars.
    return last_completed_session(stamp(at)-timedelta(minutes=30))
def folder(root):return Path(root)/"AstronautData"/"research_cache"
def write(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    raw=json.dumps(value,allow_nan=False,sort_keys=True,separators=(",",":")).encode()
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        temp=Path(f.name)
        f.write(raw)
    try:
        # Windows readers may briefly hold the destination open; retry the atomic
        # replacement rather than deleting an observed cache or losing progress.
        for attempt in range(6):
            try:
                os.replace(temp,path);break
            except PermissionError:
                if attempt==5:raise
                time.sleep(.05*(attempt+1))
    finally:temp.unlink(missing_ok=True)
def load(path,max_size=600_000):
    try:
        if path.stat().st_size>max_size:raise ValueError("oversize")
        data=json.loads(path.read_text(encoding="utf8"))
        return data if isinstance(data,dict) else {}
    except (OSError,ValueError,TypeError):return {}
def finite(x):
    try:
        f=float(x)
        return f if isfinite(f) else None
    except (TypeError,ValueError,OverflowError):return None
def normalize(frame,at,sessions=None):
    """Return the latest contiguous completed-session suffix, adjusted for returns.
    Reported actual close is separate. No imputation or incomplete daily candle.
    """
    at=stamp(at)
    if sessions is None:
        cal=calendar()
        sessions=[str(x.date()) for x in cal.sessions_in_range((at-timedelta(days=760)).date(),at.astimezone(ET).date())
                  if cal.session_close(x).to_pydatetime()+timedelta(minutes=30)<=at]
    allowed=set(sessions);rows={};duplicates=set()
    for index,row in frame.iterrows():
        try:
            day=index.date().isoformat()
            if day not in allowed:continue
            o,h,l,c,v,adj=(finite(row.get(k)) for k in ("Open","High","Low","Close","Volume","Adj Close"))
            if any(x is None for x in (o,h,l,c,v,adj)) or not 0<l<=min(o,c)<=max(o,c)<=h or not adj>0 or v<0:continue
            if day in rows:duplicates.add(day);continue
            f=adj/c
            if not isfinite(f) or f<=0:continue
            rows[day]=dict(session=day,open=o*f,high=h*f,low=l*f,close=adj,volume=v,raw_close=c,raw_high=h,raw_low=l)
        except (AttributeError,TypeError,ValueError,OverflowError):continue
    for day in duplicates:rows.pop(day,None)
    if not rows:return []
    last=max(rows);suffix=[]
    for day in reversed([d for d in sessions if d<=last]):
        if day not in rows:break
        suffix.append(rows[day])
    return suffix[::-1][-520:]

def compact(symbol,bars,bench,head,at,captured,news_at=None):
    if not bars:return None
    aligned=bool(bench and bars[-1]["session"]==bench[-1]["session"])
    # The two inputs are contiguous suffixes, aligned at their latest completed session.
    hist=metrics({b["session"]:{"close":b["close"],"open":b["open"]} for b in bars},
                 {b["session"]:{"close":b["close"],"open":b["open"]} for b in bench} if aligned else {})
    from astronaut_horizons import levels
    cutoff=stamp(bars[-1]["session"]+"T17:00:00Z")+timedelta(days=1)
    hist["horizon_levels"]=levels({b["session"]:b for b in bars},cutoff) if bars[-1]["session"]==expected(at) else {}
    d=evidence(bars,bench if aligned else [])
    pct=hist["returns_pct"];rel=hist["relative_returns_pp"]
    direction="MIXED"
    if len(bars)>=21 and pct["5"] is not None and pct["20"] is not None:
        if pct["5"]>0 and pct["20"]>0 and bars[-1]["close"]>d["sma"]["20"]:direction="UPTREND_CONTEXT"
        if pct["5"]<0 and pct["20"]<0 and bars[-1]["close"]<d["sma"]["20"]:direction="DOWNTREND_CONTEXT"
    head=[x for x in head if 0<=(at-stamp(x["published_at"])).total_seconds()<=7*86400][:8]
    return {**hist,"symbol":symbol,"benchmark":BENCHMARK.get(symbol,"QQQ"),"raw_close":bars[-1]["raw_close"],
      "close_basis":"Vendor unadjusted completed close; not a current quote","source":"Yahoo Finance via existing yfinance (private research)",
      "captured_at":captured,"news_captured_at":news_at,"daily_bars":len(bars),"trend":direction,
      "day_return_pct":100*(bars[-1]["close"]/bars[-2]["close"]-1) if len(bars)>1 else None,
      "bull":d["bull"],"bear":d["bear"],"sma":d["sma"],"atr_14_adjusted":d["atr_14"],
      "range_low_20_adjusted":d["range_low_20"],"range_high_20_adjusted":d["range_high_20"],
      "analogs":d["analogs"],"headlines":head,
      "basis":"Vendor-adjusted contiguous completed sessions; historical vintages and exchange prices not independently verified.",
      "limitations":["Historical daily price is not an executable quote.","Analog distributions are exploratory, not calibrated forecasts.","Option bid/ask and event consensus require independent inputs."],
      "decision":"PASS","execution_authorized":False}

def read(root,at):
    at=stamp(at);target=expected(at);doc=load(folder(root)/"index.json",2_000_000)
    rows=[]
    for s,row in doc.get("symbols",{}).items():
        if s not in SYMBOLS or not isinstance(row,dict):continue
        try:
            if row.get("symbol")!=s or stamp(row["captured_at"])>at or row["last_session"]>target or not row["raw_close"]>0:continue
            rows.append(dict(row,status="COMPLETED_SESSION_CONTEXT" if row["last_session"]==target else "OLDER_SESSION_CONTEXT"))
        except (KeyError,TypeError,ValueError):continue
    rows.sort(key=lambda r:SYMBOLS.index(r["symbol"]))
    failures={k:v for k,v in doc.get("errors",{}).items() if k in SYMBOLS}
    return dict(status="OBSERVED_DAILY_CONTEXT" if rows else "WAITING_FOR_FREE_DAILY_DATA",expected_session=target,
                rows=rows,covered=len(rows),expected=len(SYMBOLS),failures=failures,
                current_completed_count=sum(r["status"]=="COMPLETED_SESSION_CONTEXT" for r in rows),
                decision="PASS",execution_authorized=False,independently_verified=False)

def cycle(root,provider=None,clock=now,batch=3):
    """Bounded round-robin collection. Publish after each ticker, retain successful prior data.
    Only fetch daily bars once per newly completed session; no paid requests or new dependencies.
    """
    if not 1<=batch<=6:raise ValueError("batch size")
    if provider is None:
        import yfinance as yf
        provider=yf.Ticker
    base=folder(root);index=base/"index.json"
    doc=load(index,2_000_000);doc.setdefault("symbols",{});doc.setdefault("errors",{})
    at=stamp(clock());target=expected(at)
    if target is None:return {"status":"CALENDAR_UNAVAILABLE"}
    if doc.get("initial_session")!=target:
        doc["initial_session"]=target
        doc["initial_attempted"]=[]
    initial_history_pending=len(set(doc.get("initial_attempted",[])))<len(SYMBOLS) and any(doc["symbols"].get(s,{}).get("last_session")!=target for s in SYMBOLS)
    cursor=int(doc.get("cursor",0))%len(SYMBOLS)
    symbols=[SYMBOLS[(cursor+i)%len(SYMBOLS)] for i in range(batch)]
    for sym in symbols:
        data=load(base/(sym+".json"));bars=data.get("bars",[]);news=data.get("headlines",[])
        fetched=data.get("captured_at");news_at=data.get("news_captured_at")
        try:
            ticker=None
            if not bars or bars[-1]["session"]!=target:
                ticker=provider(sym)
                new=normalize(ticker.history(period="2y",interval="1d",auto_adjust=False,actions=False,timeout=10),stamp(clock()))
                if not new or (bars and new[-1]["session"]<bars[-1]["session"]):raise ValueError("no new completed observations")
                bars=new;fetched=stamp(clock()).isoformat()
                if bars[-1]["session"]!=target:doc["errors"][sym]="LATEST_COMPLETED_SESSION_MISSING"
                else:doc["errors"].pop(sym,None)
            # Limit current headline refresh requests to the same rotating batch.
            if not initial_history_pending and (not news_at or (at-stamp(news_at)).total_seconds()>=1200):
                try:
                    ticker=ticker or provider(sym)
                    news=headlines(ticker.get_news(count=8),stamp(clock()))
                    news_at=stamp(clock()).isoformat()
                except Exception as exc:doc["errors"][sym]="NEWS_"+type(exc).__name__
            if not bars:continue
            write(base/(sym+".json"),dict(bars=bars,captured_at=fetched,headlines=news,news_captured_at=news_at))
            benchmark=BENCHMARK.get(sym,"QQQ")
            bench=load(base/(benchmark+".json")).get("bars",[])
            row=compact(sym,bars,bench,news,stamp(clock()),fetched,news_at)
            if row:doc["symbols"][sym]=row
        except Exception as exc:doc["errors"][sym]=type(exc).__name__
        finally:
            doc["initial_attempted"]=list(dict.fromkeys(doc.get("initial_attempted",[])+[sym]))
            doc["cursor"]=(SYMBOLS.index(sym)+1)%len(SYMBOLS)
            doc["asof"]=stamp(clock()).isoformat()
            write(index,doc)
    result=read(root,clock())
    return {k:result[k] for k in ("status","covered","expected","current_completed_count","failures")}

def context(root,at,previous):
    """Merge cached historical observations into current research, never into live scanner rows."""
    current=read(root,at)
    if not current["rows"]:return previous
    symbols=dict(previous.get("symbols",{}))
    for r in current["rows"]:
        old=symbols.get(r["symbol"],{})
        if str(old.get("last_session") or "")>r["last_session"]:continue
        symbols[r["symbol"]]={**old,**r}
    return dict(previous,symbols=symbols,research_cache_status=current["status"],
                execution_authorized=False,training_authorized=False)

def model_inputs(cache,market,global_news,symbol):
    daily=next((r for r in cache.get("rows",[]) if r.get("symbol")==symbol and r.get("status")=="COMPLETED_SESSION_CONTEXT"),None)
    if not daily:return {}
    d={k:daily[k] for k in ("symbol","last_session","captured_at","raw_close","day_return_pct","returns_pct","relative_returns_pp","close_vol_20_pct","trend","bull","bear","analogs","benchmark","limitations")}
    from astronaut_horizons import consistent
    h=daily.get("horizon_levels")
    if consistent(h) and h.get("daily_end")==daily["last_session"]:
        d["adjusted_completed_levels"]={k:h[k] for k in ("weekly_state","daily_state","weekly_end","daily_end") if k in h}
    values={"daily_"+symbol:d}
    row=next((r for r in market.get("rows",[]) if r.get("ticker")==symbol and r.get("fresh") is True and r.get("session_class")=="REGULAR"),None)
    if row:values["bar_"+symbol]={k:row.get(k) for k in ("price","change","bar_end_at","vwap_est","momentum_5m_pct","momentum_15m_pct","opening_high","opening_low")}
    for i,r in enumerate(daily.get("headlines",[])[:3]):
        values["headline_"+str(i)]={k:r.get(k) for k in ("headline","published_at","publisher","url")}
    return values

def briefs(root,at,cache=None):
    at=stamp(at);cache=cache or read(root,at)
    allowed={r["symbol"]:r for r in cache["rows"] if r["status"]=="COMPLETED_SESSION_CONTEXT"}
    value=load(folder(root)/"briefs.json",1_000_000)
    out={}
    for s,brief in value.get("symbols",{}).items():
        try:
            observed=stamp(brief["asof"])
            if s in allowed and 0<=(at-observed).total_seconds()<=3600 and brief["daily_captured_at"]==allowed[s]["captured_at"] and brief["session"]==session_class(at) and brief["decision"]=="PASS" and brief["execution_authorized"] is False:
                out[s]=brief
        except (KeyError,TypeError,ValueError):continue
    return out

def model_cycle(root,market,global_news,session,at,runner=None):
    """One exact-symbol dossier per cycle; only source-backed local model output is retained."""
    from astronaut_brief_r33 import run
    at=stamp(at);runner=runner or run
    cache=read(root,at);past=briefs(root,at,cache)
    ready=[r for r in cache["rows"] if r["status"]=="COMPLETED_SESSION_CONTEXT" and r["symbol"] not in past]
    if not ready:return {"status":"WAITING_OR_RECENT","symbols":len(past),"market_inference":False}
    # Focus on actual observed evidence; never require paid quote data to describe stocks.
    item=ready[0];sym=item["symbol"]
    data=model_inputs(cache,market,global_news,sym)
    result=runner(data,session,at)
    if result.get("market_inference") is True and result.get("decision")=="PASS" and result.get("execution_authorized") is False:
        # A general reference alone does not qualify; require this ticker's numeric evidence.
        if "daily_"+sym not in result.get("sources",{}) and "bar_"+sym not in result.get("sources",{}):
            return {"status":"MISSING_EXACT_SYMBOL_REFERENCE","market_inference":False}
        past[sym]=dict(result,symbol=sym,daily_captured_at=item["captured_at"])
        write(folder(root)/"briefs.json",{"symbols":past})
    return {**result,"symbol":sym}


def cached_chart(root,symbol,frame,at):
    """Reuse observed daily bars for chart requests rather than re-fetching history.
    Reconstruct unadjusted OHLC from stored adjustment ratio; never return intraday data.
    """
    if frame not in ("1Y","3M") or symbol not in SYMBOLS:return None
    from ameiva_integrity import session_bounds
    at=stamp(at);doc=load(folder(root)/(symbol+".json"))
    try:
        rows=doc["bars"];captured=stamp(doc["captured_at"])
        if captured>at or not rows or rows[-1]["session"]!=expected(at):return None
        out=[]
        for r in rows[-(253 if frame=="1Y" else 65):]:
            bounds=session_bounds(r["session"])
            if not bounds or bounds[1]>at:continue
            ratio=r["raw_close"]/r["close"]
            o=r["open"]*ratio;h=r["raw_high"];l=r["raw_low"];c=r["raw_close"]
            # Floating point adjustment must not introduce spurious out-of-range open.
            if not all(isfinite(x) for x in (o,h,l,c)) or not 0<l<=min(o,c)+1e-8<=max(o,c)+1e-8<=h+2e-8:continue
            out.append(dict(at=bounds[0].isoformat(),end_at=bounds[1].isoformat(),session=r["session"],
                            open=o,high=h,low=l,close=c,volume=r["volume"],phase="REGULAR"))
        if not out:return None
        return dict(symbol=symbol,frame=frame,interval="1d",source="Local cached Yahoo daily completed bars",
                    captured_at=captured.isoformat(),bars=out,status="COMPLETED_VENDOR_BARS",
                    exchange_realtime_verified=False,current_phase=session_class(at),scope="REGULAR_SESSION_ONLY",
                    overnight_20_to_04_supported=False,limitation="Unadjusted vendor daily chart; historical adjusted return research is shown separately.")
    except (ValueError,TypeError,KeyError,IndexError,OverflowError):return None
