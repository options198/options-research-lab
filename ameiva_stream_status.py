"""Read existing read-only stream ledger; indicative and OPRA never conflated."""
import json,sqlite3,math,os
from datetime import datetime,timezone
from pathlib import Path
from contextlib import closing
from ameiva_snapshot_adapter import identity
from ameiva_quote_bridge_r25 import fingerprint
from ameiva_integrity import ET, session_class

def stamp(x):
    t=datetime.fromisoformat(str(x).replace("Z","+00:00"))
    if t.utcoffset() is None:raise ValueError("aware timestamp required")
    return t.astimezone(timezone.utc)
def number(x):
    if isinstance(x,bool) or not isinstance(x,(float,int)) or not math.isfinite(x):raise ValueError("invalid quote")
    return float(x)
def read(root,at,*,asof_cutoff=False):
    at=stamp(at)
    managed=Path(root)/"ameiva_supervised_stream.sqlite3"
    path=Path(os.environ.get("NOESIS_LEDGER",str(managed if os.environ.get("AMEIVA_ENABLE_OPTION_STREAM")=="1" else Path(root)/"noesis_stream.sqlite3")))
    base={"status":"MISSING_STREAM","feeds":[],"quotes":[],"independent_verification":False,"execution_authorized":False,"decision":"PASS"}
    if not path.is_file():return base
    try:
        with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True,timeout=2)) as db:
            db.execute("BEGIN")
            cutoff=at.isoformat()
            # Bridge explicitly requests a point-in-time ledger view; legacy callers are unchanged.
            where=" WHERE at<=?" if asof_cutoff else ""
            health=db.execute("SELECT h.feed,h.at,h.state FROM health h JOIN (SELECT feed,MAX(seq) seq FROM health"+where+" GROUP BY feed) latest ON h.seq=latest.seq",(cutoff,) if asof_cutoff else ()).fetchall()
            status={}
            for feed,t,state in health:
                event=db.execute("SELECT received FROM events WHERE feed=?"+(" AND received<=?" if asof_cutoff else "")+" ORDER BY seq DESC LIMIT 1",(feed,cutoff) if asof_cutoff else (feed,)).fetchone()
                age=(at-stamp(event[0])).total_seconds() if event else None
                status[feed]={"feed":feed,"last_health_at":t,"state":state,"latest_event_age_seconds":age,"recent_activity":state=="subscribed" and age is not None and 0<=age<=30 and stamp(t)<=stamp(event[0])<=at}
            rows=db.execute("SELECT e.feed,e.symbol,e.received,e.exchange_at,e.payload FROM events e JOIN (SELECT feed,symbol,MAX(seq) seq FROM events WHERE kind='q' AND feed IN ('opra','indicative')"+(" AND received<=?" if asof_cutoff else "")+" GROUP BY feed,symbol) q ON e.seq=q.seq LIMIT 500",(cutoff,) if asof_cutoff else ()).fetchall()
            quotes=[]
            for feed,symbol,received,exchange,raw in rows:
                try:
                    r=json.loads(raw)
                    ticker,expiry,side,strike=identity(symbol)
                    if not any(c.isalnum() for c in ticker) or strike<=0 or expiry<at.astimezone(ET).date().isoformat():continue
                    if r.get("S")!=symbol or r.get("T")!="q" or stamp(r["t"])!=stamp(exchange):continue
                    bid,ask,bs,az=map(number,(r["bp"],r["ap"],r["bs"],r["as"]))
                    age=(at-stamp(exchange)).total_seconds();lag=(stamp(received)-stamp(exchange)).total_seconds()
                    if not 0<bid<=ask or min(bs,az)<=0:continue
                    recent=status.get(feed,{}).get("recent_activity",False) and 0<=lag<=5 and 0<=age<=5 and stamp(received)<=at and stamp(exchange)>=stamp(status[feed]["last_health_at"]) and session_class(at)=="REGULAR"
                    quotes.append({"contract_id":symbol,"feed":feed,"bid":bid,"ask":ask,"bid_size":bs,"ask_size":az,"exchange_at":exchange,"received_at":received,"age_seconds":age,"delivery_lag_seconds":lag,"status":"RECENT_REPORTED_OPRA_UNVERIFIED" if recent and feed=="opra" else "INDICATIVE_NOT_EXECUTABLE" if feed=="indicative" else "STALE_OR_DISCONNECTED","independently_verified":False,"recent":recent,"fingerprint":fingerprint(feed,symbol,received,exchange,r)})
                except (ValueError,TypeError,KeyError,OverflowError):continue
        return dict(base,status="LOCAL_LEDGER_CONTEXT_ONLY",feeds=list(status.values()),quotes=quotes)
    except (sqlite3.Error,OSError,ValueError,TypeError):return dict(base,status="LEDGER_UNAVAILABLE_OR_INVALID")

