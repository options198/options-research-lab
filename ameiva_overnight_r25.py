"""Separate 24-hour stock observations; never use to validate regular-session option quotes."""
from datetime import datetime, timezone, timedelta, time
from math import isfinite
from threading import Lock
from collections import OrderedDict
from copy import deepcopy
from time import monotonic
import os,re
from ameiva_integrity import ET,session_bounds,stamp

UTC=timezone.utc
DEFAULT_WATCH=("SPY","QQQ","NVDA","TSLA","MU","CRWV")
def watchlist(env=None):
    env=os.environ if env is None else env
    symbols=tuple(dict.fromkeys(x.strip().upper() for x in env.get("AMEIVA_OVERNIGHT_SYMBOLS",",".join(DEFAULT_WATCH)).split(",") if x.strip()))
    if not 1<=len(symbols)<=8 or any(not re.fullmatch(r"[A-Z][A-Z0-9.-]{0,9}",s) for s in symbols):
        raise ValueError("configure 1–8 stock/ETF symbols")
    return symbols

def next_open(at,bounds=session_bounds):
    day=at.astimezone(ET).date()
    for i in range(10):
        b=bounds(day+timedelta(days=i))
        if b and b[0]>at:return b[0]
    return None

def phase(t,bounds=session_bounds):
    """Classify the provider bar label, not a claim of venue availability."""
    x=t.astimezone(ET);day=x.date();h=x.hour
    b=bounds(day)
    if b and b[0]<=t<b[1]:return "REGULAR"
    if b and 4<=h and t<b[0]:return "PREMARKET"
    if b and b[1]<=t and h<20:return "AFTER_HOURS"
    if h>=20 and bounds(day+timedelta(days=1)):return "OVERNIGHT"
    if h<4 and b:return "OVERNIGHT"
    return "UNCLASSIFIED"

def parse_label(value):
    t=datetime.fromisoformat(str(value))
    if t.utcoffset() is None:
        if t.replace(tzinfo=ET,fold=0).utcoffset()!=t.replace(tzinfo=ET,fold=1).utcoffset():raise ValueError("ambiguous Eastern wall time")
        t=t.replace(tzinfo=ET)
    return t.astimezone(UTC)

def clean(rows,symbol,at,provider,bounds=session_bounds):
    seen={};conflicts=set()
    for row in rows:
        try:
            if provider=="MOOMOO_ALL" and row.get("code")!="US."+symbol:continue
            t=parse_label(row["time_key"])
            # The vendor supplies a candle label. Wait one full bar after that
            # label rather than claiming that it is an exchange close timestamp.
            end=t+timedelta(minutes=5)
            if end>at or t<at-timedelta(hours=24):continue
            if t.minute%5 or t.second or t.microsecond:continue
            o,h,l,c,v=(float(row[k]) for k in ("open","high","low","close","volume"))
            if not all(isfinite(x) for x in (o,h,l,c,v)) or not 0<l<=min(o,c)<=max(o,c)<=h or v<0:continue
            session=phase(t,bounds)
            if session=="UNCLASSIFIED" or (provider=="YAHOO_ETH" and session=="OVERNIGHT"):continue
            key=t.isoformat()
            b={"at":key,"end_at":end.isoformat(),"session":t.astimezone(ET).date().isoformat(),
               "phase":session,"open":o,"high":h,"low":l,"close":c,"volume":v}
            if key in seen and seen[key]!=b:conflicts.add(key)
            seen[key]=b
        except (ValueError,KeyError,TypeError,OverflowError):continue
    return [seen[k] for k in sorted(seen) if k not in conflicts][-288:]

def moomoo_history(symbol,at):
    from moomoo import OpenQuoteContext,KLType,AuType,Session,RET_OK
    q=OpenQuoteContext(host="127.0.0.1",port=11111)
    try:
        d=at.astimezone(ET).date()
        ret,data,page=q.request_history_kline("US."+symbol,start=(d-timedelta(days=1)).isoformat(),
            end=d.isoformat(),ktype=KLType.K_5M,autype=AuType.NONE,max_count=1000,session=Session.ALL)
        if ret!=RET_OK or page is not None:raise RuntimeError("OpenD chart request unavailable or incomplete")
        return data.to_dict("records")
    finally:q.close()

def yahoo_extended(symbol,at):
    import yfinance as yf
    frame=yf.Ticker(symbol).history(period="5d",interval="5m",auto_adjust=False,prepost=True,timeout=8)
    rows=[]
    for t,row in frame.iterrows():
        if t.utcoffset() is None:continue
        rows.append(dict(time_key=t.isoformat(),**{k.lower():row[k] for k in ("Open","High","Low","Close","Volume")}))
    return rows

class OvernightService:
    def __init__(self,moomoo=moomoo_history,yahoo=yahoo_extended,env=None):
        self.moomoo=moomoo;self.yahoo=yahoo;self.env=os.environ if env is None else env
        self.lock=Lock();self.cache=OrderedDict()
    def chart(self,symbol,at):
        if at.utcoffset() is None:raise ValueError("aware timestamp required")
        at=at.astimezone(UTC)
        if not re.fullmatch(r"[A-Z][A-Z0-9.-]{0,9}",symbol):raise ValueError("invalid symbol")
        # Serialize OpenD chart calls (background and UI); no unbounded queue.
        if not self.lock.acquire(blocking=False):
            return self.empty(symbol,at,"PROVIDER_BUSY")
        try:
            cached=self.cache.get(symbol)
            if cached and monotonic()-cached[0]<120 and cached[1]["captured_at"]<=at.isoformat() and int(datetime.fromisoformat(cached[1]["captured_at"]).timestamp())//300==int(at.timestamp())//300:return deepcopy(cached[1])
            result=self.empty(symbol,at,"NO_24H_DATA")
            if self.env.get("AMEIVA_MOOMOO_EXISTING_RIGHTS")=="1":
                try:
                    bars=clean(self.moomoo(symbol,at),symbol,at,"MOOMOO_ALL")
                    if bars:
                        result.update(status="MOOMOO_ALL_REPORTED",source="Moomoo OpenD Session.ALL",bars=bars,overnight_capability_requested=True)
                    else:result["moomoo_status"]="NO_BARS"
                except Exception as exc:result["moomoo_status"]=type(exc).__name__
            else:result["moomoo_status"]="EXISTING_RIGHTS_NOT_CONFIGURED"
            if not result["bars"]:
                try:
                    bars=clean(self.yahoo(symbol,at),symbol,at,"YAHOO_ETH")
                    if bars:result.update(status="EXTENDED_HOURS_ONLY",source="Yahoo Finance pre/post (not overnight)",bars=bars)
                except Exception as exc:result["fallback_status"]=type(exc).__name__
            result["overnight_bars"]=sum(b["phase"]=="OVERNIGHT" for b in result["bars"])
            self.cache[symbol]=(monotonic(),deepcopy(result));self.cache.move_to_end(symbol)
            while len(self.cache)>32:self.cache.popitem(last=False)
            return result
        finally:self.lock.release()
    @staticmethod
    def empty(symbol,at,status):
        return {"symbol":symbol,"frame":"24H","interval":"5m","source":"No available 24h vendor",
                "captured_at":at.isoformat(),"bars":[],"status":status,"exchange_realtime_verified":False,
                "overnight_capability_requested":False,"overnight_bars":0,
                "limitation":"Vendor bar labels; end_at is conservative eligibility time (label + five minutes), not authenticated exchange time. No implied fill."}
