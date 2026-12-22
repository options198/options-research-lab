"""Separate extended-session observations and completed-close research."""
from datetime import datetime,timedelta,timezone
from pathlib import Path
from contextlib import closing
import sqlite3,time
from astronaut_opend import NY,price,age


def cases(bars):
    out={}
    for name,n in (("Weekly",5),("Quarterly",63)):
        try:
            b=bars[-n-1:]
            if len(b)!=n+1 or any(x["session"]>=y["session"] for x,y in zip(b,b[1:])):continue
            closes=[price(x["close"]) for x in b]
            last=closes[-1]
            avg=sum(closes[1:])/n
            move=100*(last/closes[0]-1)
            high=max(price(x["high"]) for x in b[:-1])
            low=min(price(x["low"]) for x in b[:-1])
            if high<low:continue
            bias="Bullish" if last>avg and move>0 else "Bearish" if last<avg and move<0 else "Mixed"
            out[name]=dict(sessions=n,asof=b[-1]["session"],bias=bias,move=round(move,2),
                mean=round(avg,2),bull_above=round(high,2),bear_below=round(low,2),adjusted_close=last)
        except (ValueError,TypeError,KeyError):continue
    return out


def period(stamp,calendar):
    t=stamp.astimezone(NY)
    bounds=calendar(t.date())
    if t.hour>=20:
        return "overnight" if calendar(t.date()+timedelta(days=1)) else None
    if not bounds:return None
    if t.hour<4:return "overnight"
    if t<bounds[0]:return "pre"
    if t>=bounds[1]:return "after"


def observation(row,stamp,calendar):
    if not row or row.get("suspension"):return
    label=period(stamp,calendar)
    if not label:return
    try:
        ts=datetime.fromisoformat(row["data_date"]+" "+row["data_time"])
        if ts.tzinfo is None:ts=ts.replace(tzinfo=NY)
        if age(ts,stamp)>90 or period(ts,calendar)!=label:return
        return dict(session=label,price=price(row[label+"_price"]),quote_time=ts.isoformat())
    except (ValueError,TypeError,KeyError):return


def archive(root,records):
    if not records:return
    with closing(sqlite3.connect(root/"extended.sqlite",timeout=2)) as db,db:
        db.execute("CREATE TABLE IF NOT EXISTS tape(symbol TEXT, minute TEXT, session TEXT, quote_time TEXT, price REAL, PRIMARY KEY(symbol,minute))")
        db.execute("CREATE INDEX IF NOT EXISTS by_minute ON tape(session,minute)")
        db.executemany("INSERT OR REPLACE INTO tape VALUES(?,?,?,?,?)",
            [(s,r["quote_time"][:16],r["session"],r["quote_time"],r["price"]) for s,r in records.items()])


def extended(sdk,codes):
    # Kept off the model and regular-session threads so a gateway failure cannot stall either.
    from ameiva_integrity import session_bounds
    from opend_coverage import discover,connect,quotes,now,login
    from astronaut_overnight import atomic_report
    root=Path.home()/"AstronautData"
    root.mkdir(exist_ok=True)
    ctx=None
    from opend_coverage import warm_chain
    cursor=0
    while True:
        delay=10
        try:
            slot=period(now(),session_bounds)
            if not slot:
                if ctx:
                    old,ctx=ctx,None
                    old.close()
                time.sleep(10)
                continue
            if ctx is None:
                port=discover()
                if not port:raise RuntimeError("OpenD login unavailable")
                ctx=connect(sdk,port)
                active=[]
                for i in range(0,len(codes),10):
                    batch=codes[i:i+10]
                    if ctx.subscribe(batch,[sdk.SubType.QUOTE],subscribe_push=False)[0]==0:
                        active.extend(batch)
                    else:
                        for code in batch:
                            if ctx.subscribe([code],[sdk.SubType.QUOTE],subscribe_push=False)[0]==0:active.append(code)
                if not active:raise RuntimeError("No quote subscriptions")
            login(ctx)
            data=quotes(ctx,active)
            stamp=now()
            rows={s:v for s,row in data.items() if (v:=observation(row,stamp,session_bounds))}
            atomic_report(root/"extended.json",dict(asof=stamp.isoformat(),session=slot,rows=rows,subscribed=len(active)))
            archive(root,rows)
            if slot=="pre":
                local=stamp.astimezone(NY)
                left=(session_bounds(local.date())[0]-stamp).total_seconds()
                if 15<left<=1800:
                    code=codes[cursor%len(codes)]
                    cursor+=1
                    try:warm_chain(ctx,code,local.date())
                    except Exception as exc:print("Premarket chain pending",code,type(exc).__name__,flush=True)
                    delay=5
        except Exception as exc:
            print("Extended quotes unavailable",type(exc).__name__,str(exc)[:80],flush=True)
            if ctx:
                try:ctx.close()
                except Exception:pass
            ctx=None
            delay=30
        time.sleep(delay)

def premarket(root,stamp):
    """Current NY date only. Keep the observed range separate from executable quotes."""
    local=stamp.astimezone(NY)
    day=local.date().isoformat()
    dbpath=root/"extended.sqlite"
    if not dbpath.exists() or not 4<=local.hour<=10:return {}
    out={}
    try:
        with closing(sqlite3.connect(dbpath.as_uri()+"?mode=ro",uri=True,timeout=.2)) as db:
            rows=db.execute("""SELECT symbol,quote_time,price FROM tape
                WHERE session='pre' AND minute>=? AND minute<? ORDER BY minute""",
                (day+"T04:00",day+"T09:30"))
            for code,ts,v in rows:
                p=price(v)
                when=datetime.fromisoformat(ts).astimezone(NY)
                if when.date()!=local.date() or when>local:continue
                r=out.setdefault(code,dict(high=p,low=p,count=0))
                r.update(high=max(r["high"],p),low=min(r["low"],p),last=p,time=ts,count=r["count"]+1)
    except (sqlite3.Error,ValueError,TypeError,OSError):return {}
    return out
