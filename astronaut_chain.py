"""All listed strikes and expiries, rotating quote snapshots. No trading endpoints."""
from collections import deque
from datetime import date, datetime
import math
import sqlite3
import threading
import time

from astronaut_opend import NY
from astronaut_overnight import atomic_report
from astronaut_positioning import SYMBOLS

# Shared by opening pair discovery and the background chain scan.
_lock = threading.Lock()
_requests = deque()


def reserve(background=False):
    with _lock:
        now = time.monotonic()
        while _requests and now-_requests[0] >= 30.1:
            _requests.popleft()
        if len(_requests) >= (9 if background else 10):
            return False
        _requests.append(now)
        return True


def chunks(days):
    group = []
    for day in sorted(set(days)):
        if group and (date.fromisoformat(day)-date.fromisoformat(group[0])).days >= 30:
            yield group
            group = []
        group.append(day)
    if group:
        yield group


def num(x):
    try:
        n = float(x)
        return n if math.isfinite(n) else None
    except (ValueError,TypeError):
        return None


def records(response):
    ret,frame = response
    if ret:
        raise ValueError("OpenD rejected request")
    return frame.to_dict("records")


class Surface:
    def __init__(self,db,day):
        self.db,self.day = db,day
        db.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS contracts(
          code TEXT PRIMARY KEY,s TEXT,expiry TEXT,strike REAL,right TEXT,
          suspended INTEGER,first_seen REAL,last_seen REAL);
        CREATE INDEX IF NOT EXISTS by_symbol ON contracts(s,expiry);
        CREATE TABLE IF NOT EXISTS expires(s TEXT,expiry TEXT,checked REAL,
          PRIMARY KEY(s,expiry));
        CREATE TABLE IF NOT EXISTS snapshots(
          code TEXT,received REAL,updated REAL,bid REAL,ask REAL,bs REAL,az REAL,
          volume REAL,oi REAL,iv REAL,delta REAL,gamma REAL,theta REAL,vega REAL,rho REAL,
          multiplier REAL,usable INTEGER,PRIMARY KEY(code,received)) WITHOUT ROWID;
        CREATE TABLE IF NOT EXISTS latest(
          code TEXT PRIMARY KEY,received REAL,usable INTEGER,updated REAL);
        """)
        self.listing = deque(SYMBOLS)
        self.tried = set()
        self.pending = deque()
        self.dates = {s:set() for s in SYMBOLS}
        self.done = {s:set() for s in SYMBOLS}
        self.errors = {s:0 for s in SYMBOLS}
        self.todo = deque()
        self.retry = deque()
        self.cursor = 0
        self.sweeps = 0

    def expiries(self,ctx):
        s = self.listing.popleft()
        self.tried.add(s)
        try:
            rows = records(ctx.get_option_expiration_date("US."+s))
            days = {date.fromisoformat(r["strike_time"]).isoformat() for r in rows}
            days = {d for d in days if d>=self.day}
            if not days:
                raise ValueError("no expirations")
            self.dates[s] = days
            for group in chunks(days):
                self.pending.append((s,group))
        except Exception:
            self.errors[s] += 1
            self.listing.append(s)

    def discover(self,ctx,now):
        s,days = self.pending.popleft()
        self.tried.update((s,d) for d in days)
        try:
            rows = records(ctx.get_option_chain("US."+s,start=days[0],end=days[-1]))
            seen = set()
            by_day = {day:set() for day in days}
            values = []
            for r in rows:
                code,d,k,right = r["code"],r["strike_time"],num(r["strike_price"]),r["option_type"]
                if (r["stock_owner"]!="US."+s or not code.startswith("US."+s)
                        or d not in by_day or not k or k<=0 or right not in ("CALL","PUT")
                        or code in seen):
                    raise ValueError("unexpected chain identity")
                seen.add(code)
                by_day[d].add(right)
                values.append((code,s,d,k,right,int(bool(r["suspension"])),now,now))
            valid = {d for d,sides in by_day.items() if sides=={"CALL","PUT"}}
            returned = {d for d,sides in by_day.items() if sides}
            missing = sorted(set(days)-valid)
            with self.db:
                self.db.executemany("""INSERT INTO contracts VALUES(?,?,?,?,?,?,?,?)
                    ON CONFLICT(code) DO UPDATE SET suspended=excluded.suspended,
                    last_seen=excluded.last_seen""",values)
                self.db.executemany("INSERT OR REPLACE INTO expires VALUES(?,?,?)",
                                    [(s,d,now) for d in returned])
            self.done[s].update(valid)
            if missing:
                self.errors[s] += 1
                self.pending.append((s,missing))
            self.todo.extend(sorted(seen))
        except Exception:
            self.errors[s] += 1
            self.pending.append((s,days))

    def snapshot(self,ctx,clock=time.time):
        if not self.todo and (not self.retry or self.cursor%4!=3):
            codes = self.db.execute("""SELECT c.code FROM contracts c JOIN expires e
                 ON e.s=c.s AND e.expiry=c.expiry AND e.checked=c.last_seen
                 LEFT JOIN latest l ON c.code=l.code ORDER BY l.received,c.code""")
            self.todo.extend(r[0] for r in codes)
            if self.todo:
                self.sweeps += 1
        if not self.todo and not self.retry:
            return
        self.cursor += 1
        if self.retry and (not self.todo or self.cursor%4==0):
            batch = self.retry.popleft()
        else:
            batch = list(dict.fromkeys(self.todo.popleft() for _ in range(min(400,len(self.todo)))))
        wanted = set(batch)
        try:
            rows = records(ctx.get_market_snapshot(batch))
        except Exception:
            rows = []
        now = clock()
        values = []
        for r in rows:
            code = r.get("code")
            if code not in wanted:
                continue
            try:
                dt = datetime.fromisoformat(str(r["update_time"]))
                ts = (dt if dt.tzinfo else dt.replace(tzinfo=NY)).timestamp()
            except (KeyError,ValueError,OverflowError,OSError):
                ts = None
            b,a,bs,az = [num(r.get(k)) for k in ("bid_price","ask_price","bid_vol","ask_vol")]
            good = (ts is not None and 0<=now-ts<=15 and not r.get("suspension",False)
                    and all(x is not None and x>0 for x in (b,a,bs,az)) and b<a)
            extra = [num(r.get(k)) for k in ("volume","option_open_interest",
                     "option_implied_volatility","option_delta","option_gamma","option_theta",
                     "option_vega","option_rho","option_contract_size")]
            values.append((code,now,ts,b,a,bs,az,*extra,int(good)))
            wanted.remove(code)
        with self.db:
            self.db.executemany("INSERT OR IGNORE INTO snapshots VALUES("+",".join("?"*17)+")",values)
            self.db.executemany("INSERT OR REPLACE INTO latest VALUES(?,?,?,?)",
                                [(v[0],now,v[-1],v[2]) for v in values])
        # Bisect failed groups. Single-code failures return on the next sweep.
        if wanted and len(batch)>1 and len(self.retry)<512:
            lost = sorted(wanted)
            n = (len(lost)+1)//2
            self.retry.extend(lost[i:i+n] for i in range(0,len(lost),n))

    def status(self,now):
        rows = {s:dict(expiries=len(self.dates[s]),scanned=len(self.done[s]),
                       errors=self.errors[s],contracts=0,quoted=0,fresh=0,
                       strikes=0,calls=0,puts=0) for s in SYMBOLS}
        query = """SELECT c.s,count(*),count(DISTINCT c.strike),sum(c.right='CALL'),
                  count(l.code),sum(CASE WHEN l.usable=1 AND l.updated>=? THEN 1 ELSE 0 END)
                  FROM contracts c JOIN expires e ON c.s=e.s AND c.expiry=e.expiry
                  AND c.last_seen=e.checked LEFT JOIN latest l ON c.code=l.code GROUP BY c.s"""
        for s,n,strikes,calls,quoted,fresh in self.db.execute(query,(now-15,)):
            rows[s].update(contracts=n,strikes=strikes,calls=calls,puts=n-calls,
                           quoted=quoted,fresh=fresh)
        return dict(day=self.day,updated=now,rows=rows,sweeps_started=self.sweeps,
                    inventory_ready=sum(bool(self.dates[s]) and self.done[s]==self.dates[s]
                                        for s in SYMBOLS),total=sum(r["contracts"] for r in rows.values()))


def run(ctx,start,end,root,stop):
    day = start.astimezone(NY).date().isoformat()
    while not stop.is_set() and time.time()<end.timestamp():
        db = None
        try:
            root.mkdir(parents=True,exist_ok=True)
            db = sqlite3.connect(root/("chain-"+day+".sqlite"))
            scan = Surface(db,day)
            exp = snap = publish = 0
            # Keep capacity for the primary opening subscriptions.
            chain = time.monotonic()+max(0,min(160,start.timestamp()+160-time.time()))
            refresh = time.monotonic()+3600
            while not stop.wait(.1) and time.time()<end.timestamp():
                tick = time.monotonic()
                if (tick>=refresh and all(s in scan.tried for s in SYMBOLS)
                    and all((s,d) in scan.tried for s in SYMBOLS for d in scan.dates[s])):
                    scan.tried.clear()
                    scan.dates = {s:set() for s in SYMBOLS}
                    scan.listing = deque(SYMBOLS)
                    scan.pending.clear()
                    scan.done = {s:set() for s in SYMBOLS}
                    refresh = tick+3600
                if scan.listing and tick>=exp:
                    scan.expiries(ctx)
                    exp = tick+1
                if scan.pending and tick>=chain and reserve(True):
                    scan.discover(ctx,time.time())
                    chain = time.monotonic()+3.4
                if tick>=snap:
                    scan.snapshot(ctx)
                    snap = time.monotonic()+.8
                if tick>=publish:
                    atomic_report(root/"chain-status.json",scan.status(time.time()))
                    publish = tick+10
        except Exception as exc:
            print("Chain scan retry",type(exc).__name__,str(exc)[:100],flush=True)
            stop.wait(15)
        finally:
            if db is not None:
                db.close()
