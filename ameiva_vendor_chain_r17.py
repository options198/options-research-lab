"""Bounded private vendor option-chain context. Retrieval time is never quote time."""
import json,math,os,tempfile
from datetime import datetime,timezone,date,timedelta
from pathlib import Path
from ameiva_integrity import stamp,session_class,ET
from ameiva_snapshot_adapter import identity

SYMBOLS=("CRWV","NVDA","MU","AMD","TSLA","QQQ","SPY","AVGO")
def positive(x):
    try:
        if isinstance(x,bool):return None
        x=float(x)
        return x if math.isfinite(x) and x>0 else None
    except (ValueError,TypeError,OverflowError):return None

def normalize(symbol,expiry,chain,spot,captured_at):
    out=[];seen=set();duplicate=set()
    for side,frame in (("C",chain.calls),("P",chain.puts)):
        for r in frame.to_dict("records"):
            try:
                cid=r["contractSymbol"];root,ex,right,k=identity(cid)
                if root!=symbol or ex!=expiry or right!=side or positive(r["strike"])!=k or k<=0:continue
                if cid in seen:duplicate.add(cid);continue
                seen.add(cid)
                bid,ask=positive(r.get("bid")),positive(r.get("ask"))
                if bid is None or ask is None or bid>ask:continue
                out.append(dict(contract_id=cid,underlying=symbol,expiry=ex,side=side,strike=k,bid=bid,ask=ask,
                   implied_volatility_reported=positive(r.get("impliedVolatility")),
                   quote_at=None,captured_at=stamp(captured_at).isoformat(),source="YAHOO_VENDOR_CHAIN",
                   status="UNTIMED_VENDOR_OBSERVATION",metadata_valid=False,execution_authorized=False))
            except (KeyError,ValueError,TypeError,AttributeError,OverflowError):continue
    return sorted((r for r in out if r["contract_id"] not in duplicate),
                  key=lambda r:(abs(r["strike"]-spot),r["strike"],r["side"]))[:40]

def collect(root,symbols,spots,provider=None,now=lambda:datetime.now(timezone.utc)):
    root=Path(root)/"ameiva_vendor_chain";root.mkdir(parents=True,exist_ok=True)
    if len(symbols)>2 or len(set(symbols))!=len(symbols) or any(s not in SYMBOLS for s in symbols):raise ValueError("bounded universe")
    if session_class(now())!="REGULAR":return {"status":"OUTSIDE_REGULAR_SESSION"}
    if provider is None:
        import yfinance as yf
        provider=yf.Ticker
    results={}
    for symbol in symbols:
        spot=positive(spots.get(symbol))
        if spot is None:results[symbol]="NO_FRESH_STOCK_REFERENCE";continue
        tmp=None
        try:
            t=provider(symbol);started=now();today=started.astimezone(ET).date()
            eligible=sorted(x for x in t.options if today<=date.fromisoformat(x)<=today+timedelta(days=14))
            if not eligible:results[symbol]="NO_NEAR_EXPIRY";continue
            expiry=eligible[0];chain=t.option_chain(expiry);at=now()
            if session_class(at)!="REGULAR":results[symbol]="SESSION_ENDED";continue
            rows=normalize(symbol,expiry,chain,spot,at)
            if not rows:results[symbol]="NO_USABLE_VENDOR_ROWS";continue
            payload=dict(schema="VENDOR_CHAIN_R17",symbol=symbol,captured_at=at.isoformat(),rows=rows,
                         quote_timestamps_available=False,independently_authenticated=False,execution_authorized=False)
            with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=root,delete=False) as f:
                tmp=Path(f.name);json.dump(payload,f,allow_nan=False)
            os.replace(tmp,root/(symbol+".json"));results[symbol]="CAPTURED_UNTIMED_VENDOR_ROWS"
        except Exception as exc:results[symbol]="FAILED:"+type(exc).__name__
        finally:
            if tmp is not None:tmp.unlink(missing_ok=True)
    return dict(status="PRIVATE_VENDOR_CONTEXT_ONLY",symbols=results,execution_authorized=False)

def read(root,symbol,at):
    if symbol not in SYMBOLS:return None
    try:
        path=Path(root)/"ameiva_vendor_chain"/(symbol+".json")
        if path.stat().st_size>200000:raise ValueError("oversized")
        r=json.loads(path.read_text(encoding="utf-8"))
        now=stamp(at);cap=stamp(r["captured_at"]);age=(now-cap).total_seconds()
        if r["schema"]!="VENDOR_CHAIN_R17" or r["symbol"]!=symbol or age<0 or r["execution_authorized"] is not False:raise ValueError("invalid receipt")
        if r.get("quote_timestamps_available") is not False or r.get("independently_authenticated") is not False:raise ValueError("invalid provenance")
        if session_class(cap)!="REGULAR":raise ValueError("invalid capture session")
        if not isinstance(r["rows"],list) or len(r["rows"])>40:raise ValueError("invalid row count")
        rows=[];seen=set()
        for v in r["rows"]:
            sym,ex,side,k=identity(v["contract_id"])
            if sym!=symbol or ex!=v["expiry"] or side!=v["side"] or k!=v["strike"] or ex<now.astimezone(ET).date().isoformat():continue
            if v["quote_at"] is not None or v["metadata_valid"] is not False or v["execution_authorized"] is not False:raise ValueError("invalid quote status")
            if v.get("underlying")!=symbol or v.get("source")!="YAHOO_VENDOR_CHAIN" or v.get("status")!="UNTIMED_VENDOR_OBSERVATION" or stamp(v["captured_at"])!=cap:raise ValueError("invalid row provenance")
            if v["contract_id"] in seen:raise ValueError("duplicate contract")
            seen.add(v["contract_id"])
            bid,ask=positive(v["bid"]),positive(v["ask"])
            if bid is None or ask is None or bid>ask or not all(isinstance(v[x],(int,float)) for x in ("bid","ask")):raise ValueError("invalid prices")
            iv=v.get("implied_volatility_reported")
            if iv is not None and (not isinstance(iv,(int,float)) or positive(iv) is None):raise ValueError("invalid IV")
            rows.append(v)
        return dict(r,rows=rows,age_seconds=age,status="UNTIMED_VENDOR_CONTEXT" if age<=1200 and session_class(now)=="REGULAR" and now.astimezone(ET).date()==cap.astimezone(ET).date() else "STALE_UNTIMED_VENDOR_CONTEXT")
    except (OSError,ValueError,KeyError,TypeError,AttributeError,OverflowError):return None
