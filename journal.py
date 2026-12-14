"""Local append-only, hash-chained research journal. Not WORM or admin-proof."""
import sqlite3,json,hashlib,uuid,datetime,argparse
from pathlib import Path
UTC=datetime.timezone.utc

def canonical(obj): return json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False)
def digest(prev,record): return hashlib.sha256((prev+'\n'+canonical(record)).encode()).hexdigest()
def parse_time(s):
    d=datetime.datetime.fromisoformat(s)
    if d.tzinfo is None: raise ValueError('timezone required')
    return d.astimezone(UTC)
def connect(path):
    db=sqlite3.connect(path,timeout=30,isolation_level=None)
    db.execute('PRAGMA journal_mode=WAL'); db.execute('PRAGMA recursive_triggers=ON'); db.execute('PRAGMA foreign_keys=ON'); db.execute('PRAGMA synchronous=FULL')
    db.executescript('''CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY, event_id TEXT NOT NULL UNIQUE, kind TEXT NOT NULL CHECK(kind IN ('prediction','outcome','correction','research_run')), recorded_at TEXT NOT NULL, payload TEXT NOT NULL, prev_hash TEXT NOT NULL, hash TEXT NOT NULL UNIQUE);
CREATE TRIGGER IF NOT EXISTS no_update BEFORE UPDATE ON events BEGIN SELECT RAISE(ABORT,'append only'); END;
CREATE TRIGGER IF NOT EXISTS no_delete BEFORE DELETE ON events BEGIN SELECT RAISE(ABORT,'append only'); END;'''); return db

def append(db,kind,payload,now=None):
    now=now or datetime.datetime.now(UTC); recorded=now.astimezone(UTC).isoformat()
    if kind=='prediction':
        required={'mode','model_version','data_hash','symbol','decision','as_of','target_end','forecast'}
        if not required<=payload.keys(): raise ValueError('missing prediction fields')
        if payload['mode'] not in ('shadow','replay','synthetic') or payload['decision'] not in ('CALL','PUT','PASS'): raise ValueError('invalid decision/mode')
        a,e=map(parse_time,(payload['as_of'],payload['target_end']))
        if a>now or e<=a: raise ValueError('invalid prediction horizon')
        if payload['mode']=='shadow' and e<=now: raise ValueError('expired shadow prediction')
        if payload['decision']!='PASS' and not payload.get('contract'): raise ValueError('contract required')
    db.execute('BEGIN IMMEDIATE')
    try:
        if kind in ('outcome','correction'):
            row=db.execute('SELECT kind,payload FROM events WHERE event_id=?',(payload.get('parent_id'),)).fetchone()
            if row is None: raise ValueError('unknown parent')
            if kind=='outcome':
                if row[0]!='prediction' or 'observed_at' not in payload: raise ValueError('outcome must reference prediction')
                parent=json.loads(row[1]); obs=parse_time(payload['observed_at'])
                if obs<parse_time(parent['target_end']) or obs>now: raise ValueError('invalid outcome time')
                if any(json.loads(x[0]).get('parent_id')==payload['parent_id'] for x in db.execute("SELECT payload FROM events WHERE kind='outcome'")): raise ValueError('duplicate outcome; append correction instead')
        last=db.execute('SELECT seq,hash FROM events ORDER BY seq DESC LIMIT 1').fetchone(); seq,prev=(last[0]+1,last[1]) if last else (1,'0'*64)
        event=dict(seq=seq,event_id=str(uuid.uuid4()),kind=kind,recorded_at=recorded,payload=payload); h=digest(prev,event)
        db.execute('INSERT INTO events VALUES(?,?,?,?,?,?,?)',(seq,event['event_id'],kind,recorded,canonical(payload),prev,h)); db.execute('COMMIT'); return dict(event,hash=h,prev_hash=prev)
    except Exception:
        db.execute('ROLLBACK'); raise

def verify(db,anchor=None):
    prev='0'*64; n=0; seen={0:prev}
    for seq,eid,kind,t,p,link,h in db.execute('SELECT * FROM events ORDER BY seq'):
        event=dict(seq=seq,event_id=eid,kind=kind,recorded_at=t,payload=json.loads(p))
        if seq!=n+1 or link!=prev or h!=digest(prev,event): raise ValueError(f'chain broken at {seq}')
        prev=h;n=seq;seen[n]=h
    if anchor is not None and seen.get(anchor['count'])!=anchor['head']: raise ValueError('external anchor mismatch')
    return dict(count=n,head=prev)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('db');p.add_argument('action',choices=['init','append','verify']);p.add_argument('--kind',choices=['prediction','outcome','correction','research_run']);p.add_argument('--payload');p.add_argument('--anchor');a=p.parse_args();db=connect(a.db)
    out=append(db,a.kind,json.loads(Path(a.payload).read_text())) if a.action=='append' else verify(db,json.loads(Path(a.anchor).read_text()) if a.anchor else None)
    print(json.dumps(out,indent=2))
