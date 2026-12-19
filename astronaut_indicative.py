"""Free-plan indicative options context, NOT OPRA or executable quote data.
No provider account creation, subscription purchase, order calls, credential logging, or automatic paid fallback.
"""
from datetime import datetime,date,timezone,timedelta
from pathlib import Path
from urllib.request import Request,build_opener,HTTPRedirectHandler
from urllib.parse import urlencode
from urllib.error import HTTPError
from contextlib import closing
from math import isfinite
import sqlite3,json,os,re,shutil
from ameiva_integrity import stamp,ET
from ameiva_snapshot_adapter import identity
from astronaut_research_cache import read as read_research
WATCH=("SPY","QQQ","NVDA","MU","TSLA","AMD","CRWV","AVGO")
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None
def request_data(path,params):
    if not re.fullmatch(r"/v1beta1/options/(?:snapshots/[A-Z]+|bars)",path):raise ValueError("restricted path")
    key=os.environ.get("APCA_API_KEY_ID");secret=os.environ.get("APCA_API_SECRET_KEY")
    if not key or not secret:raise ValueError("no existing free-plan credentials")
    url="https://data.alpaca.markets"+path+"?"+urlencode(params)
    req=Request(url,headers={"APCA-API-KEY-ID":key,"APCA-API-SECRET-KEY":secret,"Accept":"application/json"})
    with build_opener(NoRedirect()).open(req,timeout=12) as response:
        raw=response.read(2_000_001)
    if len(raw)>2_000_000:raise ValueError("oversized provider response")
    return json.loads(raw)
def fetch(symbol,params):
    if symbol not in WATCH or params.get("feed")!="indicative":raise ValueError("restricted data endpoint")
    return request_data("/v1beta1/options/snapshots/"+symbol,params)
def fetch_bars(contracts,at):
    if not 1<=len(contracts)<=10 or len(set(contracts))!=len(contracts):raise ValueError("limited contracts")
    for cid in contracts:identity(cid)
    # The documented historical bars endpoint has no feed parameter. Exclude the last 20 minutes,
    # even for an account with real-time rights. Never retry with any paid endpoint.
    return request_data("/v1beta1/options/bars",dict(symbols=",".join(contracts),timeframe="1Hour",
                        start=(at-timedelta(days=7)).isoformat(),end=(at-timedelta(minutes=20)).isoformat(),
                        limit=1000,sort="desc"))
def bar_rows(contracts,data,at):
    out=[]
    if not isinstance(data,dict) or not isinstance(data.get("bars"),dict):return out
    for cid,bars in data["bars"].items():
        if cid not in contracts or not isinstance(bars,list):continue
        for b in bars[:1000]:
            try:
                t=stamp(b["t"]);o,h,l,c,v=(b[k] for k in ("o","h","l","c","v"))
                if t+timedelta(hours=1)>at-timedelta(minutes=20) or t<at-timedelta(days=7) or not all(map(num,(o,h,l,c,v))) or not 0<l<=min(o,c)<=max(o,c)<=h or v<0:continue
                out.append(dict(contract_id=cid,bar_at=t.isoformat(),open=o,high=h,low=l,close=c,volume=v,
                                source="ALPACA_HISTORICAL_OPTION_AGGREGATE",bid_ask_available=False,execution_authorized=False))
            except (KeyError,TypeError,ValueError,OverflowError):continue
    return out[:1000]
def num(x):
    return isinstance(x,(int,float)) and not isinstance(x,bool) and isfinite(x)
def normalize(symbol,data,at):
    if not isinstance(data,dict) or not isinstance(data.get("snapshots"),dict):raise ValueError("invalid response")
    rows=[]
    for cid,v in list(data["snapshots"].items())[:100]:
        try:
            root,expiry,side,strike=identity(cid)
            q=v["latestQuote"];t=stamp(q["t"])
            b,a=q["bp"],q["ap"]
            if root!=symbol or date.fromisoformat(expiry)<at.astimezone(ET).date() or t>at or not all(map(num,(b,a))) or not 0<b<=a:continue
            iv=v.get("impliedVolatility")
            rows.append(dict(contract_id=cid,underlying=symbol,expiry=expiry,side=side,strike=strike,bid=b,ask=a,
                             indicative_quote_at=t.isoformat(),received_at=at.isoformat(),bid_size=q.get("bs") if num(q.get("bs")) and q["bs"]>=0 else None,
                             ask_size=q.get("as") if num(q.get("as")) and q["as"]>=0 else None,
                             implied_volatility_reported=iv if num(iv) and iv>=0 else None,source="ALPACA_INDICATIVE_NOT_OPRA",
                             status="INDICATIVE_DERIVED_RESEARCH_ONLY",quote_at=None,metadata_valid=False,execution_authorized=False))
        except (KeyError,TypeError,ValueError,AttributeError,OverflowError):continue
    return rows
def db_path(root):return Path(root)/"AstronautData"/"indicative_history.sqlite"
def db(root):
    p=db_path(root);p.parent.mkdir(parents=True,exist_ok=True)
    if shutil.disk_usage(p.parent).free<2**30 or (p.exists() and p.stat().st_size>512*1024**2):raise OSError("local storage limit")
    c=sqlite3.connect(p,timeout=2)
    c.execute("CREATE TABLE IF NOT EXISTS observations(contract TEXT, symbol TEXT, quote_time TEXT, received_time TEXT, payload TEXT, PRIMARY KEY(contract,quote_time,received_time))")
    c.execute("CREATE INDEX IF NOT EXISTS symbol_time ON observations(symbol,received_time)")
    c.execute("CREATE TABLE IF NOT EXISTS bars(contract TEXT, bar_time TEXT, received_time TEXT, payload TEXT, PRIMARY KEY(contract,bar_time,received_time))")
    return c
def cycle(root,symbol,at=None,provider=None,historical_provider=None):
    at=stamp(at or datetime.now(timezone.utc))
    if provider is None:
        if not os.environ.get("APCA_API_KEY_ID") or not os.environ.get("APCA_API_SECRET_KEY"):
            return dict(status="OPTIONAL_FREE_ALPACA_CREDENTIALS_NOT_CONFIGURED",rows=0,paid_feed=False)
        provider=fetch
        historical_provider=historical_provider or fetch_bars
    if symbol not in WATCH:raise ValueError("bounded watch")
    ref=next((r for r in read_research(root,at)["rows"] if r["symbol"]==symbol and r["status"]=="COMPLETED_SESSION_CONTEXT"),None)
    if not ref:return dict(status="WAITING_FOR_COMPLETED_STOCK_CONTEXT",rows=0)
    today=at.astimezone(ET).date();spot=ref["raw_close"]
    params=dict(feed="indicative",limit=100,expiration_date_gte=today.isoformat(),expiration_date_lte=(today+timedelta(days=21)).isoformat(),
                strike_price_gte=round(spot*.88,2),strike_price_lte=round(spot*1.12,2))
    try:
        response=provider(symbol,params);received=stamp(datetime.now(timezone.utc))
        if received<at:received=at
        rows=normalize(symbol,response,received)
        with closing(db(root)) as c,c:
            c.executemany("INSERT OR IGNORE INTO observations VALUES(?,?,?,?,?)",[(r["contract_id"],symbol,r["indicative_quote_at"],r["received_at"],json.dumps(r,allow_nan=False)) for r in rows])
        bar_count=0;bar_status="NOT_REQUESTED"
        if historical_provider is not None and rows:
            try:
                # Select by distance to the completed stock reference, not a trade recommendation.
                ids=[r["contract_id"] for r in sorted(rows,key=lambda r:abs(r["strike"]-spot))[:10]]
                historical=historical_provider(ids,received);bars=bar_rows(ids,historical,received)
                with closing(db(root)) as c,c:
                    for bar in bars:
                        payload=json.dumps(bar,allow_nan=False,sort_keys=True)
                        old=c.execute("SELECT payload FROM bars WHERE contract=? AND bar_time=? ORDER BY received_time DESC LIMIT 1",(bar["contract_id"],bar["bar_at"])).fetchone()
                        if old and old[0]==payload:continue
                        c.execute("INSERT OR IGNORE INTO bars VALUES(?,?,?,?)",(bar["contract_id"],bar["bar_at"],received.isoformat(),payload))
                bar_count=len(bars);bar_status="PARTIAL_AGGREGATES" if bars else "NO_BARS_RETURNED"
            except Exception as exc:bar_status="UNAVAILABLE_"+type(exc).__name__
        return dict(status="INDICATIVE_CONTEXT_CAPTURED" if rows else "NO_USABLE_INDICATIVE_ROWS",symbol=symbol,rows=len(rows),historical_bars=bar_count,historical_status=bar_status,
                    truncated=bool(response.get("next_page_token")),complete_chain=False,paid_feed=False,execution_authorized=False)
    except HTTPError as e:
        return dict(status={401:"AUTHENTICATION_REQUIRED",403:"ENTITLEMENT_DENIED",429:"RATE_LIMITED"}.get(e.code,"HTTP_FAILURE"),rows=0,http_status=e.code)
    except Exception as e:return dict(status="INDICATIVE_UNAVAILABLE",rows=0,error=type(e).__name__)
def read(root,at,symbol=None):
    at=stamp(at)
    base=dict(status="NO_INDICATIVE_HISTORY",rows=[],historical_observations=0,historical_option_bars=0,complete_chain=False,execution_authorized=False)
    p=db_path(root)
    if not p.is_file():return base
    try:
        with closing(sqlite3.connect(p.resolve().as_uri()+"?mode=ro",uri=True,timeout=1)) as c:
            total=c.execute("SELECT COUNT(*) FROM observations WHERE received_time<=?",(at.isoformat(),)).fetchone()[0]
            has_table=c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='bars'").fetchone()
            bars=c.execute("SELECT COUNT(*) FROM bars WHERE received_time<=?",(at.isoformat(),)).fetchone()[0] if has_table else 0
            sql="SELECT payload FROM observations WHERE received_time<=?"
            args=[at.isoformat()]
            if symbol:sql+=" AND symbol=?";args.append(symbol)
            rows=[];seen=set()
            for (raw,) in c.execute(sql+" ORDER BY received_time DESC LIMIT 200",args):
                r=json.loads(raw)
                if r["contract_id"] in seen:continue
                if r.get("metadata_valid") is not False or r.get("quote_at") is not None or r.get("execution_authorized") is not False or r.get("source")!="ALPACA_INDICATIVE_NOT_OPRA":continue
                if stamp(r["indicative_quote_at"])>stamp(r["received_at"]) or stamp(r["received_at"])>at:continue
                seen.add(r["contract_id"]);rows.append(dict(r,age_seconds=(at-stamp(r["indicative_quote_at"])).total_seconds()))
                if len(rows)>=40:break
            return dict(base,status="INDICATIVE_HISTORICAL_CONTEXT" if total else base["status"],rows=rows,historical_observations=total,historical_option_bars=bars)
    except (sqlite3.Error,ValueError,TypeError,KeyError,OSError):return dict(base,status="INDICATIVE_HISTORY_UNAVAILABLE")
