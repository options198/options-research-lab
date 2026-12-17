"""Explicit existing-entitlement, read-only option WebSocket supervisor."""
import asyncio,os,re
from pathlib import Path
from datetime import datetime,timezone
from ameiva_integrity import ET
from ameiva_snapshot_adapter import identity

def configuration(environ=None,at=None):
    env=os.environ if environ is None else environ
    if env.get("AMEIVA_ENABLE_OPTION_STREAM")!="1":return None
    feed=env.get("AMEIVA_OPTION_STREAM_FEED","indicative")
    if feed not in ("opra","indicative"):raise ValueError("invalid feed")
    if env.get("AMEIVA_OPTION_STREAM_EXISTING_RIGHTS")!="1":raise ValueError("existing feed and recording rights required")
    if not env.get("APCA_API_KEY_ID") or not env.get("APCA_API_SECRET_KEY"):raise ValueError("credentials missing")
    ids=[s.strip().upper() for s in env.get("AMEIVA_OPTION_STREAM_CONTRACTS","").split(",") if s.strip()]
    if not 1<=len(ids)<=50 or len(set(ids))!=len(ids):raise ValueError("configure 1–50 distinct actual contracts")
    now=at or datetime.now(timezone.utc)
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
    cfg=configuration()
    if cfg is None:return {"status":"OPT_IN_REQUIRED"}
    from noesis_stream import Ledger,stream
    feed,ids=cfg
    auth=credentials(os.environ)
    async def capture():
        ledger=Ledger(str(Path(root)/"ameiva_supervised_stream.sqlite3"),legacy_signals=False)
        task=asyncio.create_task(stream(ledger,feed,*auth,contract_ids=ids))
        try:
            while not stop.is_set():
                if task.done():await task;break
                if configuration()!=(feed,ids) or credentials(os.environ)!=auth:break
                await asyncio.sleep(1)
        finally:
            task.cancel()
            try:await task
            except asyncio.CancelledError:pass
            finally:ledger.db.close()
    asyncio.run(capture())
    return {"status":"STOPPED","feed":feed,"independently_authenticated":False}
