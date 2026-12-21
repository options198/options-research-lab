"""Read-only Moomoo OpenD regular-session quote recorder.
Run locally with existing market-data entitlements and storage rights.
Server receive times are NOT exchange timestamps. No trade context or orders.
"""
import argparse, hashlib, json, re, threading, time
from datetime import datetime, timezone
from pathlib import Path
from math import isfinite

def utcnow(): return datetime.now(timezone.utc).isoformat()

def normalize(data, received_at):
    """Preserve raw provider time strings; do not assert timezone or authenticity."""
    def side(key):
        levels=data.get(key) or []
        if not levels:return None,None
        return float(levels[0][0]),float(levels[0][1])
    bid,bs=side("Bid"); ask,az=side("Ask")
    flags=[]
    if any(v is None or not isfinite(v) or v<=0 for v in (bid,bs,ask,az)):
        flags.append("MISSING_OR_INVALID_PRICE_SIZE")
    elif bid>=ask:flags.append("CROSSED_OR_LOCKED")
    bt=data.get("svr_recv_time_bid");at=data.get("svr_recv_time_ask")
    if not bt or not at:flags.append("MISSING_SIDE_TIME")
    def safe(v):return v if v is not None and isfinite(v) else None
    return dict(code=data.get("code"),received_at=received_at,provider_bid_time=bt,
                provider_ask_time=at,bid=safe(bid),ask=safe(ask),bid_size=safe(bs),ask_size=safe(az),
                flags=flags,exchange_quote_at=None,feed_authenticated=False,execution_authorized=False)

def run(codes,output,seconds,port=11111,observer=None):
    from moomoo import OpenQuoteContext,OrderBookHandlerBase,SubType,RET_OK
    from ameiva_integrity import session_class
    if not 1<=len(codes)<=20 or len(set(codes))!=len(codes) or any(not re.fullmatch(r"US\.[A-Z0-9.]{1,40}",c) for c in codes):
        raise ValueError("provide 1–20 distinct actual US security codes")
    if not 1<=seconds<=23400:raise ValueError("invalid capture duration")
    if session_class(utcnow())!="REGULAR":raise RuntimeError("start during regular US equity session")
    p=Path(output);p.parent.mkdir(parents=True,exist_ok=True)
    manifest=p.with_suffix(p.suffix+".manifest.json")
    if manifest.exists():raise FileExistsError(manifest)
    counts={c:0 for c in codes};subscriptions={};errors=[];lock=threading.Lock()
    start=utcnow();q=None;stopped=False
    with p.open("x",encoding="utf-8",newline="\n") as f:
        class Handler(OrderBookHandlerBase):
            def on_recv_rsp(self,rsp_pb):
                received=utcnow()
                ret,data=super().on_recv_rsp(rsp_pb)
                with lock:
                    if stopped:return ret,data
                    if ret!=RET_OK:
                        errors.append("provider callback error")
                    else:
                        try:
                            row=normalize(data,received)
                            if row["code"] not in counts:raise ValueError("unexpected code")
                            if session_class(received)!="REGULAR":return ret,data
                            counts[row["code"]]+=1;row["sequence"]=counts[row["code"]]
                            f.write(json.dumps(row,allow_nan=False)+"\n");f.flush()
                            if observer is not None:observer.observe(row)
                        except (ValueError,TypeError,IndexError,KeyError,AttributeError,OSError):
                            errors.append("callback normalization/write failure")
                return ret,data
        try:
            q=OpenQuoteContext(host="127.0.0.1",port=port);q.set_handler(Handler())
            if observer is not None:observer.start(codes)
            for code in codes:
                ret,data=q.subscribe([code],[SubType.ORDER_BOOK],is_first_push=False,subscribe_push=True)
                subscriptions[code]={"accepted":ret==RET_OK,"message":str(data)[:300]}
            deadline=time.monotonic()+seconds
            while time.monotonic()<deadline and session_class(utcnow())=="REGULAR" and not errors:
                time.sleep(.25)
        except KeyboardInterrupt:errors.append("interrupted")
        except Exception as e:errors.append(type(e).__name__);raise
        finally:
            with lock:stopped=True
            if observer is not None:observer.finish()
            try:
                if q is not None:q.close()
            finally:
                f.flush()
                report=dict(start_at=start,end_at=utcnow(),subscriptions=subscriptions,callbacks=counts,
                            errors=errors,sha256=hashlib.sha256(p.read_bytes()).hexdigest(),
                            complete=False,rights_cleared=False,clock_verified=False,
                            independently_authenticated=False,execution_authorized=False,
                            note="Provider receipt time only; no entitlement or complete exchange coverage inferred.")
                with manifest.open("x",encoding="utf-8") as m:json.dump(report,m,indent=2)
    return report

if __name__=="__main__":
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument("--codes",nargs="+",required=True);a.add_argument("--out",required=True)
    a.add_argument("--seconds",type=int,default=600);a.add_argument("--port",type=int,default=11111)
    a.add_argument("--confirm-existing-rights",action="store_true")
    x=a.parse_args()
    if not x.confirm_existing_rights:a.error("confirm existing feed access and recording rights; no subscription purchase")
    print(json.dumps(run(x.codes,x.out,x.seconds,x.port),indent=2))

