"""Bounded, read-only Moomoo research worker. Existing rights only, no exchange-time inference."""
from decimal import Decimal
import json,hashlib,os,re,math,time,threading,shutil,socket
from collections import Counter
from datetime import datetime,timezone,timedelta
from pathlib import Path
from ameiva_moomoo_capture_r3 import normalize
MIN_FREE_BYTES=1024**3
MAX_SEGMENT_BYTES=15_000_000
SEGMENT_SECONDS=300

def now():return datetime.now(timezone.utc)

def snapshot_spots(records,symbols,at,session_reader,et):
    """Provider-reported US Eastern update time, for subscription coverage only."""
    found={}
    counts=Counter(r.get("code") for r in records)
    for r in records:
        try:
            code=r["code"];sym=code.removeprefix("US.")
            if code!="US."+sym or sym not in symbols or counts[code]!=1 or r.get("suspension") is not False:continue
            raw=r["update_time"];t=datetime.fromisoformat(raw)
            if t.tzinfo is None:t=t.replace(tzinfo=et)
            p=float(r["last_price"])
            if math.isfinite(p) and p>0 and 0<=(at-t).total_seconds()<=120 and session_reader(t)=="REGULAR":
                found[sym]={"price":p,"source":"MOOMOO_REPORTED_SNAPSHOT","reported_at":t.isoformat()}
        except (ValueError,TypeError,KeyError,OverflowError):continue
    return found

def rotating_symbols(rows,anchors,at):
    """Bounded coverage prioritization, not a directional forecast or option trade recommendation."""
    if len(anchors)!=2 or "SPY" not in anchors:return anchors
    counts=Counter(r.get("ticker") for r in rows)
    def good(r):
        try:
            t=datetime.fromisoformat(r["bar_end_at"].replace("Z","+00:00"));s=r["ticker"]
            return (counts[s]==1 and bool(re.fullmatch(r"[A-Z][A-Z0-9]{0,5}",s)) and r["fresh"] is True and r["session_class"]=="REGULAR"
                    and 0<=(at-t).total_seconds()<=120 and all(isinstance(r.get(k),(int,float)) and not isinstance(r[k],bool) and math.isfinite(r[k]) for k in ("momentum_5m_pct","momentum_15m_pct")))
        except (TypeError,ValueError,KeyError):return False
    valid={r["ticker"]:r for r in rows if good(r)}
    anchor=valid.get("QQQ")
    ranked=[]
    if anchor:
        for sym,r in valid.items():
            if r.get("sector")=="MARKET" or r["bar_end_at"]!=anchor["bar_end_at"]:continue
            score=abs(r["momentum_15m_pct"]-anchor["momentum_15m_pct"])+abs(r["momentum_5m_pct"]-anchor["momentum_5m_pct"])
            ranked.append((score,sym))
    # Round-robin across the strongest three actual recent scanner observations plus QQQ.
    pool=["QQQ"]+[sym for score,sym in sorted(ranked,key=lambda x:(-x[0],x[1]))[:3]]
    return ("SPY",pool[int(at.timestamp())//300%len(pool)])

def finite_num(v):
    try:
        x=float(v)
        return x if math.isfinite(x) else None
    except (TypeError,ValueError,OverflowError):return None

def contract_metadata(chain_rows,codes,option_snapshots,received_at):
    """Link static identity to broker-reported metadata; no independent deliverable/quote attestation."""
    counts=Counter(r.get("code") for r in chain_rows);sc=Counter(r.get("code") for r in option_snapshots)
    lookup={r.get("code"):r for r in option_snapshots if sc[r.get("code")]==1};out={}
    for r in chain_rows:
        cid=r.get("code")
        if cid not in codes or counts[cid]!=1:continue
        s=lookup.get(cid,{})
        strike=finite_num(r.get("strike_price"));expiry=r.get("strike_time");side=r.get("option_type")
        if strike is None or strike<=0 or side not in ("CALL","PUT") or not isinstance(expiry,str):continue
        matched=(s.get("option_valid") is True and s.get("option_type")==side and s.get("strike_time")==expiry and finite_num(s.get("option_strike_price"))==strike)
        owner=r.get("stock_owner","")
        try:
            root=owner.removeprefix("US.")
            suffix=datetime.strptime(expiry,"%Y-%m-%d").strftime("%y%m%d")+side[0]
            mills=Decimal(str(strike))*1000
            matched=bool(matched and owner.startswith("US.") and s.get("stock_owner",owner)==owner
                         and re.fullmatch(r"[A-Z][A-Z0-9.]{0,8}",root)
                         and mills==int(mills) and cid==owner+suffix+str(int(mills))
                         and r.get("suspension",False) is False and s.get("suspension",False) is False
                         and r.get("index_option_type") in (None,"N/A","")
                         and s.get("index_option_type") in (None,"N/A","")
                         and r.get("option_settlement_mode")!="AM")
        except (AttributeError,ValueError,TypeError,OverflowError):
            matched=False
        raw=s.get("option_contract_multiplier")
        multiplier=finite_num(raw) if matched else None
        size=finite_num(s.get("option_contract_size")) if matched else None
        basis=None
        if matched and size==100 and r.get("option_standard_type")=="STANDARD":
            if multiplier==100:basis="REPORTED_MULTIPLIER"
            elif raw in ("N/A",None,"") and owner==s.get("stock_owner") and r.get("suspension") is False:
                # US equity/ETF *scenario* only. No alteration to reported or attested fields.
                from ameiva_managed_scanner import UNIVERSE
                if root in UNIVERSE:basis="STANDARD_100_SHARE_PROXY"
        out[cid]={"identity_matched":matched,"size_basis":basis,"scenario_multiplier":100 if basis else None,"underlying":str(r.get("stock_owner","")).removeprefix("US."),"side":side,"strike":strike,"expiry":expiry,
                  "reported_standard":r.get("option_standard_type")=="STANDARD","reported_settlement_mode":str(r.get("option_settlement_mode","UNKNOWN")),
                  "reported_size":finite_num(s.get("option_contract_size")) if matched else None,
                  "reported_multiplier":finite_num(s.get("option_contract_multiplier")) if matched else None,
                  "reported_iv":finite_num(s.get("option_implied_volatility")) if matched else None,
                  "reported_delta":finite_num(s.get("option_delta")) if matched else None,
                  "reported_gamma":finite_num(s.get("option_gamma")) if matched else None,
                  "reported_theta":finite_num(s.get("option_theta")) if matched else None,
                  "reported_vega":finite_num(s.get("option_vega")) if matched else None,
                  "reported_open_interest":finite_num(s.get("option_open_interest")) if matched else None,
                  "snapshot_at":str(s.get("update_time")) if matched else None,"snapshot_received_at":received_at.isoformat(),
                  "independent_contract_identity_verified":False}
    return out

def choose(q,root,at,market_reader=None,session_reader=None,et=None,focus_symbol=None):
    from ameiva_moomoo_discovery_r23 import configured,select
    from ameiva_integrity import stamp,ET,session_class
    et=et or ET;session_reader=session_reader or session_class
    symbols=configured()
    if not symbols:
        codes=[s.strip().upper() for s in os.environ.get("AMEIVA_MOOMOO_CODES","").split(",") if s.strip()]
        return codes,{"status":"MANUAL_CODES","spots":{}}
    raw=None
    if os.environ.get("AMEIVA_MOOMOO_ROTATING_WATCH")=="1":
        if market_reader is None:
            from noesis_workspace import local_market
            market_reader=local_market
        raw=market_reader(root,at).get("rows",[])
        if focus_symbol and len(symbols)==2 and "SPY" in symbols and re.fullmatch(r"[A-Z][A-Z0-9]{0,5}",focus_symbol) and focus_symbol!="SPY":
            symbols=("SPY",focus_symbol)
        else:
            symbols=rotating_symbols(raw,symbols,at)
    spots={}
    try:
        ret,frame=q.get_market_snapshot(["US."+s for s in symbols])
        if ret==0:spots=snapshot_spots(frame.to_dict("records"),symbols,at,session_reader,et)
    except Exception:pass # a denied snapshot alone need not prevent research using an actual fresh scanner row
    if len(spots)<len(symbols):
        if market_reader is None:
            from noesis_workspace import local_market
            market_reader=local_market
        raw=market_reader(root,at).get("rows",[]) if raw is None else raw
        counts=Counter(r.get("ticker") for r in raw)
        for r in raw:
            try:
                s=r["ticker"];p=r["price"]
                if s in symbols and s not in spots and counts[s]==1 and r["fresh"] is True and r["session_class"]=="REGULAR" and math.isfinite(p) and p>0 and 0<=(at-stamp(r["bar_end_at"])).total_seconds()<=120:
                    spots[s]={"price":p,"source":"SCANNER_REPORTED_BAR","reported_at":r["bar_end_at"]}
            except (TypeError,KeyError,ValueError,OverflowError):continue
    codes=[];results={};chain_rows=[];day=at.astimezone(et).date()
    for sym,spot in sorted(spots.items()):
        try:
            ret,chain=q.get_option_chain("US."+sym,start=day.isoformat(),end=(day+timedelta(days=14)).isoformat())
            records=chain.to_dict("records") if ret==0 else []
            selected=select(records,sym,spot["price"],day) if records else []
            chain_rows.extend(r for r in records if r.get("code") in selected)
            results[sym]={"status":"DISCOVERED" if selected else "CHAIN_EMPTY_OR_DENIED","selected":len(selected)}
            codes.extend(selected)
        except Exception as exc:results[sym]={"status":"CHAIN_REQUEST_FAILED","error":type(exc).__name__}
    counts=Counter(codes);codes=[c for c in codes if counts[c]==1]
    option_snapshots=[]
    if codes:
        try:
            ret,frame=q.get_market_snapshot(codes)
            if ret==0:option_snapshots=frame.to_dict("records")
        except Exception:pass
    return codes,{"status":"DISCOVERED" if codes else "WAITING_FOR_DISCOVERED_CONTRACTS","spots":spots,"chains":results,"coverage_symbols":list(symbols),
                  "contracts":contract_metadata(chain_rows,codes,option_snapshots,datetime.now(timezone.utc))}

def cycle(root,view,stop,*,context_factory=None,handler_base=None,subtype=None,selector=None,session_reader=None,clock=now,
          disk_free=lambda p:shutil.disk_usage(p).free,seconds=SEGMENT_SECONDS,max_bytes=MAX_SEGMENT_BYTES):
    if os.environ.get("AMEIVA_MOOMOO_EXISTING_RIGHTS")!="1":return {"status":"OPT_IN_REQUIRED"}
    if session_reader is None:
        from ameiva_integrity import session_class
        session_reader=session_class
    if session_reader(clock())!="REGULAR":return {"status":"OUTSIDE_REGULAR_SESSION"}
    root=Path(root);root.mkdir(parents=True,exist_ok=True)
    if disk_free(root)<MIN_FREE_BYTES:
        view.set_status("LOW_DISK_CAPTURE_PAUSED")
        return {"status":"LOW_DISK_CAPTURE_PAUSED","minimum_free_bytes":MIN_FREE_BYTES}
    q=None;started=False;subscriptions={};callbacks={};polls={};errors=[];discovery={}
    final_status="CAPTURE_ENDED";path=None;digest=hashlib.sha256();written=0;lock=threading.Lock();closing=False;fatal=False;guard=None
    def note_error(message):
        if len(errors)<30:errors.append(message)
    def result(status,**extra):
        return dict(status=status,subscriptions=dict(subscriptions),callbacks=dict(callbacks),initial_polls=dict(polls),discovery=discovery,
                    errors=list(errors),authenticated=False,complete=False,execution_authorized=False,**extra)
    try:
        if context_factory is None:
            # Avoid SDK reconnect loop on a stopped local OpenD process.
            try:
                with socket.create_connection(("127.0.0.1",11111),timeout=2):pass
            except OSError:
                view.set_status("OPEND_PORT_UNAVAILABLE")
                return result("OPEND_PORT_UNAVAILABLE")
            from moomoo import OpenQuoteContext,OrderBookHandlerBase,SubType
            context_factory=lambda:OpenQuoteContext(host="127.0.0.1",port=11111)
            handler_base=OrderBookHandlerBase;subtype=SubType.ORDER_BOOK
        q=context_factory()
        ret,state=q.get_global_state()
        if ret!=0 or state.get("qot_logined") is not True:
            view.set_status("QUOTE_LOGIN_NOT_READY");return result("QUOTE_LOGIN_NOT_READY")
        codes,discovery=(selector or choose)(q,root,clock())
        if not codes:
            view.set_status("WAITING_FOR_DISCOVERED_CONTRACTS");return result("WAITING_FOR_DISCOVERED_CONTRACTS")
        if not 1<=len(codes)<=20 or len(set(codes))!=len(codes) or any(not re.fullmatch(r"US\.[A-Z0-9.]{1,40}",c) for c in codes):
            raise ValueError("invalid discovered codes")
        folder=root/"ameiva_raw";folder.mkdir(exist_ok=True)
        path=folder/("moomoo_"+clock().strftime("%Y%m%dT%H%M%S_%fZ")+".jsonl")
        callbacks={c:0 for c in codes};polls={c:0 for c in codes}
        begin=clock().isoformat()
        view.start(codes,require_ack=True);view.set_discovery(discovery);started=True
        with path.open("xb") as f:
            def save(data,kind,received):
                nonlocal written,fatal,guard
                if closing or guard or fatal or session_reader(received)!="REGULAR":return
                try:
                    row=normalize(data,received.isoformat());code=row["code"]
                    if code not in callbacks:raise ValueError("unexpected code")
                    row["observation_kind"]=kind
                    row["sequence"]=callbacks[code]+polls[code]+1
                    raw=(json.dumps(row,allow_nan=False)+"\n").encode("utf-8")
                    if written+len(raw)>max_bytes:guard="SEGMENT_SIZE_LIMIT";return
                    f.write(raw);f.flush();digest.update(raw);written+=len(raw)
                    if kind=="PUSH_CALLBACK":callbacks[code]+=1
                    else:polls[code]+=1
                    view.observe(row)
                except (ValueError,TypeError,KeyError,IndexError,AttributeError,OSError) as exc:
                    note_error("row_error:"+type(exc).__name__)
                    if isinstance(exc,OSError):fatal=True
            class Handler(handler_base):
                def on_recv_rsp(self,rsp):
                    ret,data=super().on_recv_rsp(rsp)
                    with lock:
                        if not closing and not fatal:
                            if ret==0:save(data,"PUSH_CALLBACK",clock())
                            else:note_error("callback_error")
                    return ret,data
            q.set_handler(Handler())
            try:
                # Do not request a cached first callback: an initial poll is labelled separately.
                for code in codes:
                    if stop.is_set() or session_reader(clock())!="REGULAR":break
                    try:
                        ret,_=q.subscribe([code],[subtype],is_first_push=False,subscribe_push=True)
                        accepted=ret==0
                        subscriptions[code]={"accepted":accepted}
                        view.set_subscription(code,accepted)
                        if accepted:
                            rt,book=q.get_order_book(code,num=1)
                            if rt==0:
                                with lock:save(dict(book,code=code),"INITIAL_POLL",clock())
                    except Exception as exc:
                        subscriptions.setdefault(code,{"accepted":False})
                        view.set_subscription(code,subscriptions[code]["accepted"])
                        note_error("subscribe_or_poll:"+type(exc).__name__)
                deadline=time.monotonic()+seconds
                next_disk=0
                while any(v["accepted"] for v in subscriptions.values()) and not stop.is_set() and not fatal and not guard and time.monotonic()<deadline and session_reader(clock())=="REGULAR":
                    if time.monotonic()>=next_disk:
                        if disk_free(root)<MIN_FREE_BYTES:guard="LOW_DISK_CAPTURE_PAUSED";break
                        next_disk=time.monotonic()+5
                    stop.wait(.25)
            finally:
                with lock:closing=True
        manifest=result("RAW_UNVERIFIED",start_at=begin,end_at=clock().isoformat(),sha256=digest.hexdigest(),rights_cleared=False,clock_verified=False,independently_authenticated=False,stop_reason=guard)
        # Preserve a verifiable manifest compatible with the existing history reader.
        with path.with_suffix(".jsonl.manifest.json").open("x",encoding="utf-8") as f:json.dump(manifest,f,allow_nan=False)
        accepted=sum(v["accepted"] for v in subscriptions.values())
        final=guard or ("CAPTURE_WRITE_FAILED" if fatal else "ORDER_BOOK_SUBSCRIPTIONS_DENIED" if not accepted else "PARTIAL_CAPTURE_RESEARCH_ONLY" if accepted<len(codes) else "RAW_UNVERIFIED")
        final_status=final
        return result(final,bytes_written=written)
    except Exception as exc:
        final_status="MOOMOO_CAPTURE_ERROR";view.set_status(final_status);return result("MOOMOO_CAPTURE_ERROR",error=type(exc).__name__)
    finally:
        if q is not None:
            try:q.close()
            except Exception:pass
        if started:view.finish(final_status)
