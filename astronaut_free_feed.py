"""Existing-entitlement Moomoo snapshots and prospective option history.
Read-only local OpenD. Provider update time is NOT an exchange quote timestamp.
No subscriptions, orders, payments, or attempts to expand an account's rights.
"""
import os, json, sqlite3, shutil
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone, timedelta, date
from ameiva_integrity import ET, stamp, session_class, session_bounds
from ameiva_moomoo_discovery_r23 import select
from astronaut_research_cache import SYMBOLS, folder, write, load, finite, now

def provider_time(value):
    t=datetime.fromisoformat(str(value))
    if t.tzinfo is None:
        a=t.replace(tzinfo=ET,fold=0);b=t.replace(tzinfo=ET,fold=1)
        if a.utcoffset()!=b.utcoffset():raise ValueError("ambiguous Eastern timestamp")
        t=a
    return stamp(t)

def snapshot_rows(records,codes,received,identity=None):
    counts=Counter(r.get("code") for r in records)
    out={}
    for r in records:
        try:
            code=r["code"]
            if code not in codes or counts[code]!=1 or r.get("suspension") is not False:continue
            at=provider_time(r["update_time"])
            if at>received:continue
            price=finite(r.get("last_price"))
            if price is None or price<=0:continue
            row=dict(code=code,price=price,provider_at=at.isoformat(),received_at=received.isoformat(),
                     source="MOOMOO_PROVIDER_SNAPSHOT",exchange_verified=False,execution_authorized=False)
            for k in ("open_price","high_price","low_price","prev_close_price","volume","bid_price","ask_price","bid_vol","ask_vol"):
                row[k]=finite(r.get(k))
            if identity is not None:
                meta=identity.get(code,{})
                if (r.get("option_valid") is not True or r.get("stock_owner")!=meta.get("stock_owner") or
                    r.get("option_type")!=meta.get("option_type") or r.get("strike_time")!=meta.get("strike_time") or
                    finite(r.get("option_strike_price"))!=finite(meta.get("strike_price"))):continue
                row.update(underlying=meta["stock_owner"].removeprefix("US."),side=meta["option_type"],
                           expiry=meta["strike_time"],strike=finite(meta["strike_price"]))
                bid,ask=row["bid_price"],row["ask_price"]
                if bid is None or ask is None or not 0<bid<=ask:row.update(bid_price=None,ask_price=None,bid_vol=None,ask_vol=None)
                for k in ("option_contract_size","option_open_interest","option_implied_volatility","option_delta","option_gamma","option_theta","option_vega","option_rho"):
                    row[k]=finite(r.get(k))
            else:row["symbol"]=code.removeprefix("US.")
            out[code]=row
        except (KeyError,TypeError,ValueError,OverflowError):continue
    return out

def read(root,at):
    at=stamp(at);doc=load(folder(root)/"moomoo_snapshots.json",2_000_000)
    def rows(key):
        result=[]
        for r in doc.get(key,{}).values():
            try:
                t=stamp(r["provider_at"]);receipt=stamp(r["received_at"])
                if not t<=receipt<=at:continue
                fresh=0<=(at-t).total_seconds()<=120 and (at-receipt).total_seconds()<=120 and session_class(t)=="REGULAR" and session_class(at)=="REGULAR"
                result.append(dict(r,fresh=fresh,classification="RECENT_PROVIDER_UPDATE" if fresh else "OLDER_PROVIDER_OBSERVATION"))
            except (KeyError,TypeError,ValueError):continue
        return result
    stock=rows("stocks");options=rows("options")
    return dict(status=doc.get("status","WAITING_FOR_EXISTING_OPEND_RIGHTS"),stocks=stock,options=options,
                stock_recent=sum(r["fresh"] for r in stock),option_recent=sum(r["fresh"] for r in options),
                expected=len(SYMBOLS),catalog_status=doc.get("catalog_status","WAITING"),archived_snapshots=doc.get("archived_snapshots",0),historical_bars=doc.get("historical_bars",0),
                history_status=doc.get("history_status","WAITING"),last_attempt=doc.get("last_attempt"),
                decision="PASS",execution_authorized=False,exchange_verified=False)

def records(q, codes):
    rc,frame=q.get_market_snapshot(codes)
    if rc!=0:raise RuntimeError("SNAPSHOT_DENIED_OR_UNAVAILABLE")
    return frame.to_dict("records")

def archive(root,rows,q,at,doc,clock=now):
    """Append unique observed snapshots, and reserve at most 8 new history codes per rolling week.
    History source is option OHLCV, not historical executable bid/ask.
    """
    path=folder(root)/"moomoo_history.sqlite"
    path.parent.mkdir(parents=True,exist_ok=True)
    if shutil.disk_usage(path.parent).free<1024**3 or (path.exists() and path.stat().st_size>250_000_000):
        doc["history_status"]="LOCAL_STORAGE_LIMIT";return
    with closing(sqlite3.connect(path,timeout=5)) as db:
        db.executescript("""create table if not exists snapshots(code,provider_at,received_at,payload,primary key(code,provider_at,payload));
        create table if not exists history_attempts(code,attempted_at,primary key(code,attempted_at));
        create table if not exists bars(code,bar_at,received_at,payload,primary key(code,bar_at));""")
        for r in rows.values():
            payload={k:v for k,v in r.items() if k!="received_at"}
            db.execute("insert or ignore into snapshots values(?,?,?,?)",(r["code"],r["provider_at"],r["received_at"],json.dumps(payload,sort_keys=True,allow_nan=False)))
        db.commit()
        count=db.execute("select count(*) from history_attempts where attempted_at>=?",((at-timedelta(days=7)).isoformat(),)).fetchone()[0]
        # Only one new contract per UTC date; leave room in provider's shared quota.
        prior=db.execute("select 1 from history_attempts where attempted_at>=?",(at.date().isoformat(),)).fetchone()
        eligible=[r for r in rows.values() if r["expiry"]>at.astimezone(ET).date().isoformat() and not db.execute("select 1 from history_attempts where code=?",(r["code"],)).fetchone()]
        if count<8 and not prior and eligible:
            r=eligible[0];code=r["code"]
            db.execute("insert into history_attempts values(?,?)",(code,at.isoformat()));db.commit()
            try:
                rc,frame,_=q.request_history_kline(code,start=(at.astimezone(ET).date()-timedelta(days=14)).isoformat(),
                    end=(at.astimezone(ET).date()-timedelta(days=1)).isoformat(),ktype="K_DAY",autype="NONE",max_count=100)
                if rc!=0:raise RuntimeError("HISTORY_DENIED_OR_UNAVAILABLE")
                n=0
                for v in frame.to_dict("records"):
                    try:
                        day=date.fromisoformat(str(v["time_key"])[:10]);o,h,l,c,vol=[finite(v[k]) for k in ("open","high","low","close","volume")]
                        if v.get("code")!=code or not session_bounds(day) or not day<at.astimezone(ET).date() or not all(x is not None for x in (o,h,l,c,vol)) or not 0<l<=min(o,c)<=max(o,c)<=h or vol<0:continue
                        payload=dict(open=o,high=h,low=l,close=c,volume=vol,source="MOOMOO_REPORTED_OPTION_DAILY_BAR",exchange_verified=False)
                        db.execute("insert or ignore into bars values(?,?,?,?)",(code,day.isoformat(),stamp(clock()).isoformat(),json.dumps(payload,allow_nan=False)));n+=1
                    except (KeyError,ValueError,TypeError):continue
                doc["history_status"]="OBSERVED_OPTION_BARS" if n else "NO_VALID_HISTORICAL_BARS"
            except Exception as e:doc["history_status"]="HISTORY_UNAVAILABLE_"+type(e).__name__
        db.commit()
        doc["archived_snapshots"]=db.execute("select count(*) from snapshots").fetchone()[0]
        doc["historical_bars"]=db.execute("select count(*) from bars").fetchone()[0]

def cycle(root,context_factory=None,clock=now):
    if os.environ.get("AMEIVA_MOOMOO_EXISTING_RIGHTS")!="1":return {"status":"OPT_IN_REQUIRED"}
    at=stamp(clock());path=folder(root)/"moomoo_snapshots.json";doc=load(path,2_000_000)
    doc["last_attempt"]=at.isoformat();doc.setdefault("stocks",{});doc.setdefault("options",{})
    if session_class(at)!="REGULAR":return {"status":"OUTSIDE_REGULAR_SESSION"}
    q=None
    try:
        if context_factory is None:
            from moomoo import OpenQuoteContext
            context_factory=lambda:OpenQuoteContext(host="127.0.0.1",port=11111)
        q=context_factory()
        codes=["US."+s for s in SYMBOLS]
        try:raw=records(q,codes)
        except RuntimeError:
            # One unsupported symbol must not prevent all other stock observations.
            raw=[]
            for i in range(0,len(codes),12):
                try:raw.extend(records(q,codes[i:i+12]))
                except RuntimeError:continue
            if not raw:raise RuntimeError("STOCK_SNAPSHOTS_DENIED")
        receipt=stamp(clock())
        obs=snapshot_rows(raw,codes,receipt)
        for code,row in obs.items():
            if row["provider_at"]>=doc["stocks"].get(code,{}).get("provider_at",""):doc["stocks"][code]=row
        doc["status"]="PROVIDER_OBSERVATIONS" if obs else "NO_VALID_STOCK_SNAPSHOTS"
        # One rotating chain per minute; stock snapshots every 20 seconds.
        last=doc.get("last_chain_attempt")
        if not last or (at-stamp(last)).total_seconds()>=60:
            i=int(doc.get("cursor",0))%len(SYMBOLS);sym=SYMBOLS[i];doc["cursor"]=(i+1)%len(SYMBOLS)
            doc["last_chain_attempt"]=at.isoformat()
            spot=obs.get("US."+sym);day=at.astimezone(ET).date()
            if spot and 0<=(receipt-stamp(spot["provider_at"])).total_seconds()<=120:
                try:
                    rc,frame=q.get_option_chain("US."+sym,start=day.isoformat(),end=(day+timedelta(days=14)).isoformat())
                    if rc!=0:raise RuntimeError("CHAIN_DENIED")
                    chain=frame.to_dict("records")
                    from astronaut_feeds_r34 import catalog
                    try:
                        catalog(root,sym,chain,stamp(clock()))
                        doc["catalog_status"]="RECORDED"
                    except (OSError,sqlite3.Error,ValueError) as exc:
                        doc["catalog_status"]="BLOCKED_"+type(exc).__name__
                    selected=[]
                    for expiry in sorted({r.get("strike_time") for r in chain if isinstance(r.get("strike_time"),str)})[:3]:
                        selected.extend(select([r for r in chain if r.get("strike_time")==expiry],sym,spot["price"],day,per_side=2))
                    if selected:
                        identity={r["code"]:r for r in chain if r.get("code") in selected}
                        raw_options=records(q,selected)
                        options=snapshot_rows(raw_options,selected,stamp(clock()),identity)
                        for code,row in options.items():
                            if row["provider_at"]>=doc["options"].get(code,{}).get("provider_at",""):doc["options"][code]=row
                        archive(root,options,q,at,doc,clock)
                    doc["chain_status"]="OBSERVED_SELECTED_CONTRACTS" if selected else "NO_SELECTED_CONTRACTS"
                except Exception as e:doc["chain_status"]="OPTION_SOURCE_UNAVAILABLE_"+type(e).__name__
            else:doc["chain_status"]="WAITING_FOR_RECENT_STOCK"
        # Retain only active expiry rows and bound the desk payload. The archive is separate.
        doc["options"]={k:r for k,r in doc["options"].items() if r["expiry"]>=at.astimezone(ET).date().isoformat()}
        doc["options"]=dict(sorted(doc["options"].items(),key=lambda r:r[1]["received_at"],reverse=True)[:600])
    except Exception as exc:doc["status"]="PROVIDER_UNAVAILABLE_"+type(exc).__name__
    finally:
        if q is not None:
            try:q.close()
            except Exception:pass
        write(path,doc)
    result=read(root,clock())
    return {k:v for k,v in result.items() if k not in ("stocks","options")}


def historical_context(root,at,contracts):
    path=folder(root)/"moomoo_history.sqlite";at=stamp(at)
    if not path.exists() or not contracts:return []
    try:
        with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True,timeout=1)) as db:
            out=[]
            for code in list(dict.fromkeys(contracts))[:4]:
                bars=[]
                for day,seen,payload in db.execute("select bar_at,received_at,payload from bars where code=? and received_at<=? order by bar_at desc limit 14",(code,at.isoformat())):
                    r=json.loads(payload)
                    if day>=at.astimezone(ET).date().isoformat() or stamp(seen)>at or r.get("source")!="MOOMOO_REPORTED_OPTION_DAILY_BAR":continue
                    bars.append(dict(r,session=day,received_at=seen))
                if bars:out.append(dict(code=code,bars=bars[:5],source="MOOMOO_HISTORICAL_OPTION_OHLCV_NOT_NBBO"))
            return out
    except (sqlite3.Error,ValueError,TypeError,KeyError,OSError):return []
