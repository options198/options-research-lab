"""Broker observations and experimental buy-at-ask expiration scenarios."""
from datetime import datetime,timedelta,timezone
import math,statistics,re,os,time,threading
from functools import lru_cache
from astronaut_opend import NY,age

def number(v):
    if isinstance(v,bool):raise ValueError()
    f=float(v)
    if not math.isfinite(f):raise ValueError()
    return f

def maybe(v):
    try:return number(v)
    except (ValueError,TypeError):return None

def analytics(ctx,codes,stamp,archive=None):
    if not codes:return {}
    ret,df=ctx.get_market_snapshot(list(dict.fromkeys(codes)))
    if ret:return {}
    stamp=stamp or datetime.now(timezone.utc)
    out={}
    records=df.to_dict("records")
    if archive is not None:
        archive.put("spec",[r for r in records if r.get("code") in codes])
    for row in records:
        try:
            c=row["code"]
            if c not in codes or row.get("suspension") or age(row["update_time"],stamp)>15:continue
            metrics={k:number(row["option_"+k]) for k in ("delta","gamma","theta","vega","rho","implied_volatility","strike_price","contract_size")}
            if not -1<=metrics["delta"]<=1 or metrics["implied_volatility"]<=0:continue
            out[c]=dict(metrics,asof=row["update_time"])
        except (ValueError,TypeError,KeyError,OverflowError):continue
    return out

@lru_cache(maxsize=128)
def bounds(day):
    from ameiva_integrity import session_bounds
    return session_bounds(day)

def scenario(symbol,quote,opt,metrics,bars,stamp,calendar=bounds):
    match=re.fullmatch(r"US\."+re.escape(symbol)+r"(\d{6})([CP])(\d+)",opt["contract"])
    if not match or metrics["contract_size"]!=100:return None
    expiry=datetime.strptime(match[1],"%y%m%d").date()
    strike=int(match[3])/1000
    if strike!=metrics["strike_price"]:return None
    day=stamp.astimezone(NY).date()
    left=(expiry-day).days
    if not 0<=left<=14 or not calendar(expiry):return None
    market=calendar(day)
    if not market or not market[0]<=stamp<market[1]:return None
    previous=day-timedelta(days=1)
    while (day-previous).days<=10 and not calendar(previous):previous-=timedelta(days=1)
    if len(bars)<121 or bars[-1]["session"]!=previous.isoformat():return None
    years=bars[-253:]
    if any(a["session"]>=b["session"] for a,b in zip(years,years[1:])):return None
    minutes=sum((s[1]-max(stamp,s[0])).total_seconds()/60 for i in range(left+1)
                if (s:=calendar(day+timedelta(days=i))))
    if minutes<5:return None
    closes=[number(b["close"]) for b in years]
    if min(closes)<=0:return None
    horizon=minutes/390
    n=math.ceil(horizon)
    moves=[math.log(b/a)*math.sqrt(horizon/n) for a,b in zip(closes,closes[n:])]
    spot=number(quote["price"])
    ask=number(opt["ask"])
    if not 0<opt["bid"]<=ask or spot<=0:return None
    fee=number(os.getenv("ASTRONAUT_CONTRACT_COST","0"))
    if fee<0:return None
    side=1 if match[2]=="C" else -1
    pnl=[100*(max(0,side*(spot*math.exp(r)-strike))-ask)-fee for r in moves]
    return dict(ev=round(statistics.mean(pnl),2),samples=len(pnl),cost=fee,days=round(horizon,2),
                breakeven=round(strike+side*(ask+fee/100),3))

def enrich(symbol,r,metrics,bars,now):
    for k in ("call","put"):
        opt=r.get(k)
        if not opt:continue
        g=metrics.get(opt["contract"])
        try:
            if g and age(g["asof"],now)<=15:
                opt["greeks"]=g
                opt["estimate"]=scenario(symbol,r["quote"],opt,g,bars,now)
        except (TypeError,ValueError,KeyError,OverflowError,ImportError):pass

def positions(ctx,sdk):
    ret,frame=ctx.get_acc_list()
    if ret:raise RuntimeError("Account list unavailable")
    accounts=[r for r in frame.to_dict("records") if r["trd_env"]==sdk.TrdEnv.REAL and
              "US" in (r.get("trdmarket_auth") or []) and r.get("acc_status","ACTIVE")=="ACTIVE"]
    wanted=os.getenv("ASTRONAUT_ACCOUNT")
    if wanted:accounts=[r for r in accounts if str(r["acc_id"])==wanted]
    if len(accounts)!=1:raise RuntimeError("Select one US account using ASTRONAUT_ACCOUNT" if accounts else "No eligible US account")
    ret,frame=ctx.position_list_query(trd_env=sdk.TrdEnv.REAL,acc_id=accounts[0]["acc_id"],refresh_cache=True)
    if ret:raise RuntimeError("Position query denied or unavailable")
    rows=[]
    for row in frame.to_dict("records"):
        if not str(row["code"]).startswith("US.") or not number(row["qty"]):continue
        rows.append(dict(code=row["code"],side=str(row.get("position_side","")),quantity=number(row["qty"]),
            cost=maybe(row.get("average_cost",row.get("cost_price"))),mark=maybe(row.get("nominal_price")),
            pnl=maybe(row.get("pl_val")) if row.get("pl_val_valid",True) else None))
    return rows

LAST={}
def poll():
    import moomoo as sdk
    from opend_coverage import discover
    global LAST
    while True:
        ctx=None
        try:
            port=discover()
            if not port:raise RuntimeError("OpenD login unavailable")
            ctx=sdk.OpenSecTradeContext(filter_trdmarket=sdk.TrdMarket.US,host="127.0.0.1",port=port,security_firm=sdk.SecurityFirm.FUTUINC)
            while True:
                LAST=dict(rows=positions(ctx,sdk),at=time.time(),status="Synced")
                time.sleep(30)
        except Exception as e:
            LAST=dict(rows=[],status=str(e)[:90] if type(e)==RuntimeError else type(e).__name__)
        finally:
            if ctx:
                try:ctx.close()
                except Exception:pass
        time.sleep(60)

def portfolio():
    item=LAST
    if item.get("at") and time.time()-item["at"]>75:return dict(rows=[],status="Stale · broker sync pending")
    return item or dict(rows=[],status="Connecting to OpenD")
