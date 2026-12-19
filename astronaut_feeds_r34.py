"""Private research. Provider receipts never become exchange timestamps."""
from pathlib import Path
from contextlib import closing
from datetime import datetime,timezone
import sqlite3,json,re,hashlib,math,shutil
from ameiva_global_news_r25 import cycle
def issuer_news(root,**kwargs):
    return cycle(root,feeds={'Yahoo Finance watchlist':'https://feeds.finance.yahoo.com/rss/2.0/headline?s=SPY,QQQ,IWM,NVDA,TSLA,MU,CRWV&region=US&lang=en-US'},**kwargs)
def valid(r,at):
    try:
        b,a=r['bid'],r['ask']
        t=datetime.fromisoformat(r['received_at'])
        return (bool(re.fullmatch(r'US\.[A-Z.]+\d{6}[CP]\d+',r['code'])) and not r.get('flags') and
                all(type(x) in (int,float) and math.isfinite(x) for x in (a,b)) and 0<b<a and
                t.utcoffset() is not None and t<=at and r.get('observation_kind') in ('PUSH_CALLBACK','INITIAL_POLL'))
    except (KeyError,TypeError,ValueError,OverflowError):return False
def detail(book,at):
    rows=[]
    for r in book.get('rows',[]):
        if valid(r,at) and r.get('recent_receipt') is True and r['observation_kind']=='PUSH_CALLBACK' and (at-datetime.fromisoformat(r['received_at'])).total_seconds()<=10:
            rows.append({k:r.get(k) for k in ('code','bid','ask','received_at','receipt_age_seconds')})
    return dict(recent_books=rows[:16],authenticated=False,discovery=book.get('discovery',{}).get('status'),coverage=book.get('discovery',{}).get('coverage_symbols',[]))
def archive(root):
    root=Path(root)
    folder=root/'AstronautData'
    folder.mkdir(exist_ok=True)
    path=folder/'option_history.sqlite'
    if shutil.disk_usage(folder).free<2**30 or (path.exists() and path.stat().st_size>2**30):return dict(status='STORAGE_PAUSED')
    now=datetime.now(timezone.utc)
    errors=[];processed=0
    with closing(sqlite3.connect(path)) as db:
        db.executescript('''create table if not exists segments(name primary key,hash unique,discarded);
        create table if not exists quotes(hash,line,code,received,bid,ask,kind,primary key(hash,line));
        create index if not exists contract_time on quotes(code,received);''')
        for p in sorted((root/'ameiva_raw').glob('moomoo_*.jsonl')):
            m=p.with_suffix('.jsonl.manifest.json')
            if not m.exists() or db.execute('select 1 from segments where name=?',(p.name,)).fetchone():continue
            if processed>=12:break
            try:
                if p.stat().st_size>64*1024**2:raise ValueError('size')
                meta=json.loads(m.read_text(encoding='utf8'))
                raw=p.read_bytes();h=hashlib.sha256(raw).hexdigest()
                if h!=meta['sha256']:raise ValueError('hash')
                bad=0
                with db:
                    if not db.execute('insert or ignore into segments values(?,?,0)',(p.name,h)).rowcount:continue
                    for i,line in enumerate(raw.splitlines()):
                        r=json.loads(line)
                        if not valid(r,now) or meta.get('subscriptions',{}).get(r['code'],{}).get('accepted') is not True:
                            bad+=1;continue
                        db.execute('insert into quotes values(?,?,?,?,?,?,?)',(h,i,r['code'],datetime.fromisoformat(r['received_at']).astimezone(timezone.utc).isoformat(),r['bid'],r['ask'],r['observation_kind']))
                    db.execute('update segments set discarded=? where hash=?',(bad,h))
                processed+=1
            except (OSError,ValueError,KeyError,TypeError,AttributeError) as e:errors.append([p.name,type(e).__name__])
        count,codes,first,last,push=db.execute("select count(*),count(distinct code),min(received),max(received),sum(kind='PUSH_CALLBACK') from quotes").fetchone()
        listed=0
        if (folder/'chains.sqlite').exists():
            with closing(sqlite3.connect(folder/'chains.sqlite')) as chains:listed=chains.execute('select count(*) from listed').fetchone()[0]
        return dict(status='PARTIAL_RESEARCH_HISTORY' if count else 'NO_ACCEPTED_ROWS',contract_days=listed,rows=count,contracts=codes,first=first,last=last,pushes=push or 0,discarded=db.execute('select sum(discarded) from segments').fetchone()[0] or 0,errors=errors[:4],complete_chain=False,exchange_authenticated=False)
def headlines(news,at):
    sources={f['source'] for f in news['feeds'] if f.get('fresh')}
    rows=[]
    for r in news['rows']:
        try:
            published=datetime.fromisoformat(r['published_at'])
            seen=datetime.fromisoformat(r['first_seen_at'])
            if r['source'] in sources and published<=seen<=at and (at-published).total_seconds()<=3600:
                rows.append(dict(source=r['source'],title=r['title'][:200],published=r['published_at'],delay_seconds=int((seen-published).total_seconds())))
        except (KeyError,TypeError,ValueError):continue
    return sorted(rows,key=lambda x:x['published'],reverse=True)[:6]
def catalog(root,symbol,records,at):
    folder=Path(root)/'AstronautData'
    folder.mkdir(exist_ok=True)
    path=folder/'chains.sqlite'
    if shutil.disk_usage(folder).free<2**30 or (path.exists() and path.stat().st_size>512*1024**2):raise OSError('storage limit')
    rows=[]
    for r in records:
        m=re.fullmatch(r'US\.'+re.escape(symbol)+r'(\d{6})([CP])(\d+)',str(r.get('code')))
        if not m:continue
        try:expiry=datetime.strptime(m[1],'%y%m%d').date().isoformat()
        except ValueError:continue
        rows.append((at.date().isoformat(),symbol,r['code'],expiry,m[2],int(m[3])/1000,at.isoformat()))
    with closing(sqlite3.connect(path,timeout=1)) as db,db:
        db.execute('create table if not exists listed(day,symbol,code,expiry,side,strike,first_seen,primary key(day,code))')
        db.executemany('insert or ignore into listed values(?,?,?,?,?,?,?)',rows)
    return len(rows)


def rejection_reason(row, meta, at):
    """Explain the original archive predicate without promoting any record."""
    if not isinstance(row, dict):
        return "BAD_RECORD"
    code = row.get("code")
    if not isinstance(code, str) or not re.fullmatch(r'US\.[A-Z.]+\d{6}[CP]\d+',code):
        return "NON_OPTION_OR_BAD_CODE"
    if row.get("flags"):
        return "FLAGGED"
    bid, ask = row.get("bid"), row.get("ask")
    if not all(type(x) in (int,float) and math.isfinite(x) for x in (bid,ask)):
        return "MISSING_OR_INVALID_PRICE"
    if not 0 < bid < ask:
        return "NONPOSITIVE_LOCKED_OR_CROSSED"
    if row.get("observation_kind") not in ("PUSH_CALLBACK","INITIAL_POLL"):
        return "OTHER_OBSERVATION"
    if not valid(row,at):
        return "RECEIPT_TIME"
    subs = meta.get("subscriptions")
    sub = subs.get(code) if isinstance(subs,dict) else None
    if not isinstance(sub,dict) or sub.get("accepted") is not True:
        return "SUBSCRIPTION_UNCONFIRMED"
    return "ARCHIVE_ELIGIBLE_ONLY"


def audit_segments(root, batch=4):
    """Read-only replay of already indexed segments. Separate audit database."""
    from collections import Counter
    folder = Path(root)/"AstronautData"
    original = folder/"option_history.sqlite"
    if not original.exists():
        return {"status":"WAITING_FOR_ARCHIVE"}
    with closing(sqlite3.connect(original.resolve().as_uri()+"?mode=ro",uri=True)) as src:
        segments = src.execute("SELECT name,hash,discarded FROM segments ORDER BY name").fetchall()
    totals, errors = Counter(), Counter()
    inspected = discarded = mismatches = done = 0
    at = datetime.now(timezone.utc)
    with closing(sqlite3.connect(folder/"archive_audit_r39.sqlite")) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS audit(sha PRIMARY KEY, counts, manifest)")
        for name, sha, expected in segments:
            cached = db.execute("SELECT counts FROM audit WHERE sha=?", (sha,)).fetchone()
            if cached:
                counts = Counter(json.loads(cached[0]))
            elif inspected >= batch:
                continue
            else:
                try:
                    if Path(name).name!=name or not name.startswith("moomoo_") or not name.endswith(".jsonl"):
                        raise ValueError("name")
                    p = Path(root)/"ameiva_raw"/name
                    manifest = p.with_suffix(".jsonl.manifest.json")
                    if p.stat().st_size>64*1024**2 or manifest.stat().st_size>8*1024**2:
                        errors["OVERSIZE"]+=1
                        continue
                    m = manifest.read_bytes()
                    meta = json.loads(m)
                    raw = p.read_bytes()
                    if not isinstance(meta,dict) or meta.get("sha256")!=sha or hashlib.sha256(raw).hexdigest()!=sha:
                        errors["HASH_MISMATCH"]+=1
                        continue
                    counts = Counter()
                    for line in raw.splitlines():
                        try:
                            reason = rejection_reason(json.loads(line),meta,at)
                        except (ValueError,OverflowError,TypeError):
                            reason = "PARSE_ERROR"
                        counts[reason]+=1
                    db.execute("INSERT OR IGNORE INTO audit VALUES(?,?,?)",
                               (sha,json.dumps(counts),hashlib.sha256(m).hexdigest()))
                    inspected+=1
                except (OSError,ValueError,TypeError) as exc:
                    errors[type(exc).__name__]+=1
                    continue
            totals.update(counts)
            done+=1
            discarded+=expected
            mismatches+=int(sum(counts.values())-counts["ARCHIVE_ELIGIBLE_ONLY"]!=expected)
    return dict(status="PARTIAL" if errors or done<len(segments) else
                ("COUNT_MISMATCH" if mismatches else "REPLAYED" if segments else "EMPTY"),
                segments=len(segments), audited_segments=done,
                original_discarded=sum(s[2] for s in segments),audited_discarded=discarded,
                mismatched_segments=mismatches, reasons=dict(totals),errors=dict(errors),
                exchange_authenticated=False,execution_authorized=False)
