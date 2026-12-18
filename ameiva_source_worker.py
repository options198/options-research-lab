"""Opt-in local source collection. Read-only data endpoints, no orders or purchases."""
import os,re
from urllib.error import HTTPError
from datetime import datetime,timezone
from pathlib import Path

STATUS={"active":False,"last_cycle":None,"sources":{}}

def configured():
    cik_list=os.environ.get("AMEIVA_SEC_CIKS","").split(",")
    symbols=os.environ.get("AMEIVA_OPRA_SYMBOLS","").split(",")
    ciks=sorted({x.strip() for x in cik_list if x.strip()})
    tickers=sorted({x.strip().upper() for x in symbols if x.strip()})
    if len(ciks)>10 or any(not re.fullmatch(r"[0-9]{1,10}",x) for x in ciks):
        raise ValueError("invalid SEC CIK configuration")
    if len(tickers)>4 or any(not re.fullmatch(r"[A-Z][A-Z0-9.]{0,9}",x) for x in tickers):
        raise ValueError("configure at most four OPRA symbols per explicitly approved collection cycle")
    return ciks,tickers

def cycle(root, *, sec_capture=None, chain_capture=None, export_snapshot=None, regular_session=None):
    from collect import chain
    from ameiva_snapshot_adapter import export
    from ameiva_integrity import current_session
    if sec_capture is None:
        from noesis_workspace import capture_sec_once
        sec_capture=capture_sec_once
    chain_capture=chain_capture or chain
    export_snapshot=export_snapshot or export
    at=datetime.now(timezone.utc)
    root=Path(root)
    root.mkdir(parents=True,exist_ok=True)
    ciks,symbols=configured()
    status={}
    for cik in ciks:
        key="SEC:"+cik
        if not os.environ.get("SEC_USER_AGENT"):
            status[key]={"status":"MISSING_USER_AGENT"}
            continue
        try:
            sec_capture(root,cik)
            status[key]={"status":"CAPTURED_UNVERIFIED"}
        except Exception as exc:
            status[key]={"status":"FAILED","error_type":type(exc).__name__}
    allow_opra=os.environ.get("AMEIVA_OPRA_COLLECTION_APPROVED")=="1"
    regular=regular_session if regular_session is not None else current_session(at)["state"]=="REGULAR"
    for symbol in symbols:
        key="OPRA:"+symbol
        if not allow_opra or not os.environ.get("APCA_API_KEY_ID") or not os.environ.get("APCA_API_SECRET_KEY"):
            status[key]={"status":"BLOCKED_APPROVAL_OR_CREDENTIALS"}
            continue
        if not regular:
            status[key]={"status":"OUTSIDE_REGULAR_SESSION"}
            continue
        tag=at.strftime("%Y%m%dT%H%M%S_%fZ")
        raw=root/"ameiva_raw"/("opra_"+symbol+"_"+tag+".json")
        output=root/("ameiva_contracts_"+symbol+"_"+tag+".csv")
        try:
            chain_capture(symbol,raw)
            result=export_snapshot(raw,output)
            status[key]={"status":"CAPTURED_UNVERIFIED","rows":result["rows"],"file":output.name}
        except HTTPError as exc:
            code=exc.code
            status[key]={"status":"AUTH_OR_ENTITLEMENT_DENIED" if code in (401,403) else "RATE_LIMITED" if code==429 else "HTTP_FAILURE","http_status":code}
        except Exception as exc:
            status[key]={"status":"FAILED","error_type":type(exc).__name__}
    STATUS.update(last_cycle=at.isoformat(),sources=status)
    return status

def worker(root,stop,interval=300):
    if interval<300:
        raise ValueError("minimum collection interval is five minutes")
    STATUS["active"]=True
    try:
        while not stop.is_set():
            try:cycle(root)
            except Exception as exc:
                STATUS.update(sources={"configuration":{"status":"FAILED","error_type":type(exc).__name__}})
            if stop.wait(interval):
                break
    finally:
        STATUS["active"]=False

