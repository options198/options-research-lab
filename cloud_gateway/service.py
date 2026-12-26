"""Private, bounded research gateway. All signals stay PASS."""
from datetime import datetime,timezone,timedelta
import csv, io, json, math, os, secrets, sqlite3, statistics, threading, time
from urllib.request import Request, urlopen
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit,parse_qs
from ameiva_managed_scanner import UNIVERSE
from ameiva_integrity import current_session, session_bounds, ET, calendar
from astronaut_treasury_r30 import cycle as treasury_cycle
from .moomoo import Client, GatewayError, SYMBOL

UTC=timezone.utc
CODES=tuple("US."+s for s in UNIVERSE)
PRIORITY=("SPY","QQQ","IWM","TSLA","NVDA","MU")
def numeric(x):
    return isinstance(x,(int,float)) and not isinstance(x,bool) and math.isfinite(x)
def pos(x): return numeric(x) and x>0
def now(): return datetime.now(UTC)
def ms_time(x):
    if not pos(x): return None
    try: return datetime.fromtimestamp(x/1000,UTC)
    except (ValueError,OverflowError,OSError): return None
def receipt_base(at):
    return {"source":"Moomoo REST","received_at":at.isoformat(),"decision":"PASS",
            "research_only":True,"execution_authorized":False,"independent_verification":False}
def observation(row,at,session):
    result=receipt_base(at)
    t=ms_time(row.get("update_time"))
    age=(at-t).total_seconds() if t else None
    price=row.get("last_price"); prev=row.get("prev_close_price")
    basic_valid=pos(price) and pos(prev) and row.get("suspension") is not True
    # Aggregate timestamp is max across sessions, not an independent time for bid/ask or Greeks.
    status="MISSING_OR_INVALID"
    if t and basic_valid and age>=0:
        if session["state"]!="REGULAR": status="OUTSIDE_REGULAR_SNAPSHOT"
        elif age<=5 and row.get("data_date")==at.astimezone(ET).date().isoformat(): status="FRESH_PROVIDER_SNAPSHOT"
        else: status="STALE_OR_SESSION_MISMATCH"
    bid,ask=row.get("bid_price"),row.get("ask_price")
    spread=(ask-bid)/((ask+bid)/2) if pos(bid) and pos(ask) and bid<=ask else None
    result.update({"symbol":row.get("code"),"status":status,"provider_at":t.isoformat() if t else None,
      "age_seconds":age,"regular_price":price if pos(price) else None,
      "previous_close":prev if pos(prev) else None,"daily_return":price/prev-1 if basic_valid else None,
      "intraday_return":price/row["open_price"]-1 if basic_valid and pos(row.get("open_price")) else None,
      "provider_vwap":row.get("avg_price") if pos(row.get("avg_price")) and pos(row.get("volume")) else None,
      "bid":bid if pos(bid) else None,"ask":ask if pos(ask) else None,"spread_fraction":spread,
      "pre_price":row.get("pre_price") if pos(row.get("pre_price")) else None,
      "after_price":row.get("after_price") if pos(row.get("after_price")) else None,
      "overnight_price":row.get("overnight_price") if pos(row.get("overnight_price")) else None,
      "session_field_timestamps_verified":False,"executable_quote":False})
    if row.get("option_valid") is True:
        result["option"]={k:row.get(k) for k in ("option_strike_price","option_contract_multiplier","option_type",
          "option_open_interest","option_implied_volatility","delta","gamma","theta","vega","rho","volume","bid_vol","ask_vol")}
    return result
def scan_result(raw,at,session,codes=CODES):
    rows=raw["data"].get("snapshot_list",[])
    if not isinstance(rows,list): raise GatewayError("INVALID_SNAPSHOT_LIST")
    seen={}
    for r in rows:
        if not isinstance(r,dict) or r.get("code") not in codes: continue
        code=r["code"]
        if code in seen: raise GatewayError("DUPLICATE_SYMBOL")
        seen[code]=observation(r,at,session)
    fresh=[r for r in seen.values() if r["status"]=="FRESH_PROVIDER_SNAPSHOT"]
    aligned=[r for r in fresh if r["age_seconds"] is not None]
    returns=[r["daily_return"] for r in aligned if r["daily_return"] is not None]
    # Only exact full universe coverage; timestamps must be within 5 seconds.
    synced=bool(codes) and len(returns)==len(codes) and max((r["age_seconds"] for r in aligned),default=0)-min((r["age_seconds"] for r in aligned),default=0)<=5
    breadth={"scope":"Astronaut universe only, not exchange-wide","status":"SYNCHRONIZED" if synced else "INSUFFICIENT",
             "advancing":sum(v>0 for v in returns) if synced else None,"declining":sum(v<0 for v in returns) if synced else None,
             "unchanged":sum(v==0 for v in returns) if synced else None}
    if synced and codes==CODES:
        for code,r in seen.items():
            group=UNIVERSE.get(code[3:])
            bench="US.SMH" if group in ("SEMIS","SEMI_EQUIPMENT") else "US.QQQ"
            if bench in seen: r["relative_return"]=r["daily_return"]-seen[bench]["daily_return"]
    return dict(receipt_base(at),session=session,requested=len(codes),observed=len(seen),fresh=len(fresh),
                missing=[c for c in codes if c not in seen],breadth=breadth,rows=list(seen.values()))

def vix_daily(at):
    url="https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv"
    with urlopen(Request(url,headers={"User-Agent":"Astronaut private research"}),timeout=10) as r:
        if r.geturl()!=url: raise GatewayError("UNEXPECTED_REDIRECT")
        raw=r.read(4_000_001)
    if len(raw)>4_000_000: raise GatewayError("OVERSIZE_RESPONSE")
    rows=[]
    for row in csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))):
        day=datetime.strptime(row["DATE"],"%m/%d/%Y").date()
        value=float(row["CLOSE"])
        if day<=at.astimezone(ET).date() and pos(value): rows.append((day,value))
    if not rows: raise GatewayError("NO_VIX_HISTORY")
    day,value=max(rows)
    return {"source":url,"effective_date":day.isoformat(),"close":value,"frequency":"DAILY",
            "intraday":False,"received_at":now().isoformat(),"publication_timestamp":None}

def cached_receipt(data,age):
    result=dict(data,cached=True,cache_age_seconds=round(age,2),decision="PASS")
    if "rows" in result:
        result["rows"]=[dict(r,status="CACHED_NOT_LIVE") for r in result["rows"]]
        result["fresh"]=0
        result["breadth"]={"scope":"Astronaut universe only","status":"CACHED_NOT_LIVE"}
    if "quotes" in result:
        result["quotes"]=[dict(r,status="CACHED_NOT_LIVE") for r in result["quotes"]]
    return result

def daily_stats(rows,at):
    clean={}
    for r in rows:
        if not isinstance(r,dict): continue
        try:
            day=datetime.strptime(str(r["date"]),"%Y%m%d").date()
            bounds=session_bounds(day)
            vals=[r[k] for k in ("open","high","low","close","volume")]
            o,h,l,c,v=vals
            if not bounds or bounds[1]>at or not all(numeric(x) for x in vals) or not 0<l<=min(o,c)<=max(o,c)<=h or v<0: continue
            if day in clean: raise GatewayError("DUPLICATE_DAILY_BAR")
            clean[day]=c
        except (KeyError,ValueError,TypeError): continue
    ordered=sorted(clean)
    recent=ordered[-21:]
    expected=list(calendar().sessions_in_range(recent[0].isoformat(),recent[-1].isoformat())) if len(recent)==21 else []
    consecutive=len(expected)==21 and [x.date() for x in expected]==recent
    rv=statistics.stdev([math.log(clean[b]/clean[a]) for a,b in zip(recent,recent[1:])])*math.sqrt(252) if consecutive else None
    return {"completed_bars":len(clean),"last_completed_day":ordered[-1].isoformat() if ordered else None,
            "annualized_realized_volatility_20d":rv,"adjustment":"unadjusted; corporate actions not reconciled"}
class Archive:
    def __init__(self,path):
        self.path=path
        Path(path).parent.mkdir(parents=True,exist_ok=True)
        with sqlite3.connect(path) as db: db.execute("create table if not exists receipts (id integer primary key, kind text, at text, payload text)")
    def save(self,kind,payload):
        with sqlite3.connect(self.path) as db:
            db.execute("insert into receipts(kind,at,payload) values (?,?,?)",(kind,now().isoformat(),json.dumps(payload,allow_nan=False)))
            db.execute("delete from receipts where at < ?",((now()-timedelta(days=7)).isoformat(),))
class Gateway:
    def __init__(self,client=None,archive=None):
        self.client=client
        self.archive=archive
        self.lock=threading.Lock()
        self.cache={}
    def api(self):
        if self.client is None: self.client=Client.from_env()
        return self.client
    def get(self,route,args):
        # Single-flight, cache bounded requests; fail closed rather than serving stale cache as fresh.
        key=(route,tuple(sorted(args.items())))
        with self.lock:
            entry=self.cache.get(key)
            ttl=60 if route=="scan" else 300
            if entry and time.monotonic()-entry[0]<ttl:
                return cached_receipt(entry[1],time.monotonic()-entry[0])
            if route=="permissions":
                data={"permissions":self.api().permissions(),**receipt_base(now())}
            elif route=="scan":
                raw=self.api().snapshot(list(CODES)); at=now()
                data=scan_result(raw,at,current_session(at))
            elif route=="options":
                sym=args.get("symbol","QQQ")
                if sym not in UNIVERSE: raise GatewayError("INVALID_UNDERLYING")
                start=now().astimezone(ET).date(); end=start+timedelta(days=14)
                chain=self.api().chain("US."+sym,start.isoformat(),end.isoformat())["data"].get("option_chain",[])
                valid=[r for r in chain if isinstance(r,dict) and r.get("stock_owner")=="US."+sym and r.get("option_standard_type")=="STANDARD" and SYMBOL.fullmatch(str(r.get("code",""))) and pos(r.get("strike_price"))]
                # Small deterministic sample near underlying; explicit incomplete chain quote coverage.
                stock=self.api().snapshot(["US."+sym])["data"].get("snapshot_list",[])
                price=next((r.get("last_price") for r in stock if r.get("code")=="US."+sym),None)
                selected=sorted(valid,key=lambda r:(abs(r["strike_price"]-price),r.get("strike_time",""),r["code"]))[:40] if pos(price) else []
                at=now(); data=dict(receipt_base(at),underlying=sym,chain_count=len(valid),quoted_sample_count=len(selected),
                   full_chain_quoted=False,contracts=selected,quotes=[])
                if selected:
                    raw=self.api().snapshot([r["code"] for r in selected]); at=now()
                    data["quotes"]=scan_result(raw,at,current_session(at),tuple(r["code"] for r in selected))["rows"]
                    data["received_at"]=at.isoformat()
            elif route=="history":
                sym=args.get("symbol","QQQ")
                if not SYMBOL.fullmatch("US."+sym): raise GatewayError("INVALID_SYMBOL")
                # Historical options explicitly requested by exact vendor code, never inferred.
                if sym not in UNIVERSE and not os.getenv("ASTRONAUT_ALLOW_OPTION_HISTORY")=="1": raise GatewayError("OPTION_HISTORY_DISABLED")
                at=now(); day=at.astimezone(ET).date().isoformat()
                raw=self.api().history("US."+sym,day)
                rows=raw["data"].get("kline_list",[])
                if not isinstance(rows,list): raise GatewayError("INVALID_HISTORY")
                received=now();data=dict(receipt_base(received),symbol=sym,bars=rows,**daily_stats(rows,received),
                    pagination_complete=not bool(raw.get("pagination",{}).get("has_more") or raw["data"].get("next_time")))
            elif route=="macro":
                data=receipt_base(now())
                for name,fn in (("treasury",lambda:treasury_cycle(os.getenv("ASTRONAUT_DATA_DIR","/tmp/astronaut-data"))),("vix",lambda:vix_daily(now()))):
                    try: data[name]=fn()
                    except Exception: data[name]={"status":"UNAVAILABLE"}
                data["economic_calendar"]={"status":"LINKS_ONLY","sources":["https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm","https://www.bls.gov/schedule/","https://www.bea.gov/news/schedule"]}
            else: raise GatewayError("UNKNOWN_ROUTE")
            if self.archive is not None: self.archive.save(route,data)
            if len(self.cache)>=100: self.cache.clear()
            self.cache[key]=(time.monotonic(),data)
            return data

def handler(gateway,token):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args): pass
        def reply(self,code,data):
            raw=json.dumps(data,allow_nan=False).encode()
            self.send_response(code); self.send_header("Content-Type","application/json")
            self.send_header("Cache-Control","no-store");self.send_header("Content-Length",str(len(raw)))
            self.end_headers(); self.wfile.write(raw)
        def do_GET(self):
            u=urlsplit(self.path)
            if u.path in ("/","/healthz"):
                return self.reply(200,{"service":"astronaut-cloud-gateway","status":"ok","research_only":True,
                     "execution_authorized":False,"data_authenticated":False,"universe_size":len(CODES)})
            if not token or not secrets.compare_digest(self.headers.get("Authorization",""),"Bearer "+token):
                return self.reply(401,{"status":"UNAUTHORIZED","decision":"PASS"})
            if u.path not in ("/api/permissions","/api/scan","/api/options","/api/history","/api/macro"):
                return self.reply(404,{"status":"NOT_FOUND"})
            try:
                q=parse_qs(u.query,max_num_fields=2)
                if set(q)-{"symbol"} or any(len(v)!=1 for v in q.values()): raise GatewayError("INVALID_QUERY")
                result=gateway.get(u.path.split("/")[-1],{k:v[0] for k,v in q.items()})
                self.reply(200,result)
            except GatewayError as e: self.reply(503,{"status":str(e),"decision":"PASS","execution_authorized":False})
            except Exception: self.reply(503,{"status":"DATA_UNAVAILABLE","decision":"PASS","execution_authorized":False})
    return Handler

def startup_diagnostics(gateway, token):
    """Log only bounded diagnostics, never credentials, raw quotes or responses."""
    receipt = {"event": "ASTRO_GATEWAY_STARTUP", "at": now().isoformat(),
               "research_only": True, "execution_authorized": False,
               "credential_names_present": {k: bool(os.getenv(k)) for k in
                   ("MOOMOO_APP_KEY", "MOOMOO_PRIVATE_KEY", "ASTRONAUT_GATEWAY_TOKEN")}}
    if not token or not all(receipt["credential_names_present"].values()):
        receipt["status"] = "CREDENTIALS_MISSING"
        return receipt
    receipt["status"] = "PROBE_COMPLETE"
    for route, args in (("permissions", {}), ("scan", {}), ("options", {"symbol": "QQQ"}),
                        ("history", {"symbol": "QQQ"})):
        try:
            data = gateway.get(route, args)
            out = {"status": "PROVIDER_RESPONSE"}
            if route == "scan":
                out.update({k: data[k] for k in ("requested", "observed", "fresh")})
                out["session"] = data["session"]["state"]
                out["timestamped"] = sum(bool(r.get("provider_at")) for r in data["rows"])
                out["vwap_present"] = sum(r.get("provider_vwap") is not None for r in data["rows"])
            elif route == "options":
                out.update({k: data[k] for k in ("chain_count", "quoted_sample_count")})
                out["quotes_observed"] = len(data["quotes"])
                out["iv_present"] = sum(numeric(r.get("option", {}).get("option_implied_volatility")) for r in data["quotes"])
                out["delta_present"] = sum(numeric(r.get("option", {}).get("delta")) for r in data["quotes"])
            elif route == "history":
                out["completed_bars"] = data["completed_bars"]
                out["volatility_available"] = data["annualized_realized_volatility_20d"] is not None
            receipt[route] = out
        except GatewayError as e:
            # GatewayError labels from our own adapter are controlled, but still
            # restrict the public log to a known safe character and length set.
            label = str(e)
            receipt[route] = {"status": label if label in (
                "CREDENTIALS_MISSING", "INVALID_ED25519_KEY", "RATE_LIMIT", "RATE_LIMIT_COOLDOWN",
                "PROVIDER_REJECTED", "TRANSPORT_FAILURE", "INVALID_PAYLOAD", "HTTP_401", "HTTP_403",
                "HTTP_400", "HTTP_404", "HTTP_500", "HTTP_503") else "DATA_UNAVAILABLE"}
        except Exception:
            receipt[route] = {"status": "DATA_UNAVAILABLE"}
        if route == "permissions" and receipt[route]["status"] != "PROVIDER_RESPONSE":
            break
    return receipt

def emit_startup_diagnostics(gateway, token):
    print(json.dumps(startup_diagnostics(gateway, token), separators=(",", ":")), flush=True)

def main():
    token=os.getenv("ASTRONAUT_GATEWAY_TOKEN","")
    if token and len(token)<32: raise SystemExit("Gateway token must be at least 32 characters")
    archive=Archive(os.path.join(os.getenv("ASTRONAUT_DATA_DIR","/tmp/astronaut-data"),"receipts.sqlite")) if os.getenv("ASTRONAUT_ARCHIVE_ENABLED")=="1" else None
    gateway=Gateway(archive=archive)
    server=ThreadingHTTPServer(("0.0.0.0",int(os.getenv("PORT","10000"))),handler(gateway,token))
    threading.Thread(target=emit_startup_diagnostics,args=(gateway,token),daemon=True).start()
    server.serve_forever()
if __name__=="__main__": main()
