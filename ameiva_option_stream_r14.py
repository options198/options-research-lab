"""Explicit existing-entitlement, read-only option WebSocket supervisor."""
import asyncio,os,re,time
from pathlib import Path
from datetime import datetime,timezone
from ameiva_integrity import ET
from ameiva_snapshot_adapter import identity

def configuration(environ=None,at=None,root=None):
    env=os.environ if environ is None else environ
    if env.get("AMEIVA_ENABLE_OPTION_STREAM")!="1":return None
    feed=env.get("AMEIVA_OPTION_STREAM_FEED","indicative")
    if feed not in ("opra","indicative"):raise ValueError("invalid feed")
    if env.get("AMEIVA_OPTION_STREAM_EXISTING_RIGHTS")!="1":raise ValueError("existing feed and recording rights required")
    if not env.get("APCA_API_KEY_ID") or not env.get("APCA_API_SECRET_KEY"):raise ValueError("credentials missing")
    ids=[s.strip().upper() for s in env.get("AMEIVA_OPTION_STREAM_CONTRACTS","").split(",") if s.strip()]
    now=at or datetime.now(timezone.utc)
    automatic=env.get("AMEIVA_OPTION_STREAM_AUTO_DISCOVERY")=="1"
    if automatic:
        if ids or root is None or feed!="opra" or env.get("AMEIVA_OPRA_COLLECTION_APPROVED")!="1":raise ValueError("automatic discovery requires approved OPRA snapshots, root and no manual contracts")
        symbols=sorted({s.strip().upper() for s in env.get("AMEIVA_OPRA_SYMBOLS","").split(",") if s.strip()})
        if not 1<=len(symbols)<=4 or any(not re.fullmatch(r"[A-Z][A-Z0-9.]{0,9}",s) for s in symbols):raise ValueError("configure 1–4 discovery symbols")
        from ameiva_contract_discovery_r21 import from_local
        ids=from_local(root,now,symbols)
    if (not ids and not automatic) or len(ids)>50 or len(set(ids))!=len(ids):raise ValueError("configure 1–50 distinct actual contracts")
    if now.utcoffset() is None:raise ValueError("timezone required")
    day=now.astimezone(ET).date().isoformat()
    for s in ids:
        if not re.fullmatch(r"[A-Z0-9.]{1,6}\d{6}[CP]\d{8}",s):raise ValueError("invalid contract")
        ticker,expiry,side,strike=identity(s)
        if expiry<day or strike<=0 or not any(ch.isalnum() for ch in ticker):raise ValueError("invalid or expired contract")
    return feed,ids

def credentials(environ):
    return environ.get("APCA_API_KEY_ID"),environ.get("APCA_API_SECRET_KEY")

def run(root,stop):
    cfg=configuration(root=root)
    if cfg is None:return {"status":"OPT_IN_REQUIRED"}
    from noesis_stream import Ledger,stream
    feed,ids=cfg
    if not ids:return {"status":"WAITING_FOR_DISCOVERED_CONTRACTS","feed":feed}
    auth=credentials(os.environ)
    async def capture():
        ledger=Ledger(str(Path(root)/"ameiva_supervised_stream.sqlite3"),legacy_signals=False)
        task=asyncio.create_task(stream(ledger,feed,*auth,contract_ids=ids))
        try:
            next_config_check=0
            while not stop.is_set():
                if task.done():await task;break
                if credentials(os.environ)!=auth:break
                if time.monotonic()>=next_config_check:
                    if configuration(root=root)!=(feed,ids):break
                    next_config_check=time.monotonic()+30
                await asyncio.sleep(1)
        finally:
            task.cancel()
            try:await task
            except asyncio.CancelledError:pass
            finally:ledger.db.close()
    asyncio.run(capture())
    return {"status":"STOPPED","feed":feed,"independently_authenticated":False}
