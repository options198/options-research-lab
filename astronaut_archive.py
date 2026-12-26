"""Private Moomoo archive. Single SQLite writer, no account or trading APIs."""
import json
import queue
import re
import sqlite3
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from astronaut_opend import NY
from astronaut_overnight import atomic_report
from astronaut_positioning import SYMBOLS, setup, score, positive

ROOT = Path.home() / "AstronautData"
RESULT = "moomoo-first100.json"
STATUS = "moomoo-coverage.json"
STUDY = "moomoo-selected-call-v1"


def database(path):
    db = sqlite3.connect(path, timeout=5)
    db.executescript("""
    PRAGMA journal_mode=WAL;
    CREATE TABLE IF NOT EXISTS contract_specs(
      day TEXT,code TEXT,received REAL,multiplier REAL,strike REAL,PRIMARY KEY(day,code,received));
    CREATE TABLE IF NOT EXISTS books(
      day TEXT, code TEXT, received REAL, bt REAL, at REAL, bid REAL, ask REAL,
      bs REAL, az REAL, PRIMARY KEY(day,code,received));
    CREATE TABLE IF NOT EXISTS prints(
      day TEXT,code TEXT,seq TEXT,ts REAL,received REAL,price REAL,size INTEGER,
      kind TEXT,source TEXT,book REAL,side TEXT,PRIMARY KEY(day,code,seq));
    CREATE TABLE IF NOT EXISTS bars(
      day TEXT,s TEXT,m INTEGER,o REAL,h REAL,l REAL,c REAL,PRIMARY KEY(day,s,m));
    CREATE TABLE IF NOT EXISTS coverage(
      day TEXT,s TEXT,m INTEGER,code TEXT,PRIMARY KEY(day,s,m));
    CREATE TABLE IF NOT EXISTS pressure(
      day TEXT,code TEXT,m INTEGER,a REAL,b REAL,n INTEGER,PRIMARY KEY(day,code,m));
    CREATE TABLE IF NOT EXISTS signals(
      day TEXT,s TEXT,m INTEGER,event TEXT,result TEXT,PRIMARY KEY(day,s));
    CREATE TABLE IF NOT EXISTS frozen(id INTEGER PRIMARY KEY,report TEXT);
    """)
    return db


def stamp(value):
    dt = datetime.fromisoformat(str(value))
    return (dt if dt.tzinfo else dt.replace(tzinfo=NY)).timestamp()


def owner(code, day):
    match = re.fullmatch(r"US\.([A-Z]+)(\d{6})([CP])([0-9]+)", code)
    if match and match[1] in SYMBOLS and match[2] >= day[2:].replace("-",""):
        return match[1],match[3]
    raise ValueError("invalid contract")


class Session:
    def __init__(self, db, start, end):
        self.db = db
        self.day = start.astimezone(NY).date().isoformat()
        self.open,self.end = start.timestamp(),end.timestamp()
        self.books = {}
        self.since = {}
        self.last = None
        self.loaded = set()

    def spec(self,row,received):
        code = row["code"]
        owner(code,self.day)
        self.db.execute("INSERT OR IGNORE INTO contract_specs VALUES(?,?,?,?,?)",
            (self.day,code,received,positive(row["option_contract_size"]),positive(row["option_strike_price"])))

    def book(self, row, received):
        code = row["code"]
        owner(code,self.day)
        b,bs = map(positive,row["Bid"][0][:2])
        a,az = map(positive,row["Ask"][0][:2])
        bt,at = (stamp(row["svr_recv_time_"+k]) for k in ("bid","ask"))
        if not self.open <= received < self.end:
            return
        self.db.execute("INSERT OR IGNORE INTO books VALUES(?,?,?,?,?,?,?,?,?)",
                        (self.day,code,received,bt,at,b,a,bs,az))
        self.books[code] = (received,bt,at,b,a)

    def trade(self, row, received):
        code = row["code"]
        s,right = owner(code,self.day)
        ts = stamp(row["time"])
        if not self.open <= ts <= received < self.end:
            return
        p,size = positive(row["price"]),positive(row["volume"])
        seq = str(row["sequence"])
        if not seq.isdigit() or int(seq)<=0 or not size.is_integer():
            raise ValueError("invalid print")
        kind,source = str(row["type"]),str(row["push_data_type"])
        side,ref = None,None
        if code in self.books:
            seen,bt,at,b,a = self.books[code]
            if (source=="REALTIME" and kind in ("AUTO_MATCH","INTER_AUTO_MATCH","NORMAL")
                    and received-ts<=5 and self.open<=min(bt,at)
                    and ts-min(bt,at)<=5 and max(bt,at)<=seen<ts
                    and b<a and (a-b)/a<=.15):
                ref = seen
                side = "A" if p==a else "B" if p==b else None
        inserted = self.db.execute("INSERT OR IGNORE INTO prints VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (self.day,code,seq,ts,received,p,int(size),kind,source,ref,side)).rowcount
        if inserted and side and right=="C":
            amt = p*size*100
            self.db.execute("""INSERT INTO pressure VALUES(?,?,?,?,?,?)
                ON CONFLICT(day,code,m) DO UPDATE SET a=a+excluded.a,b=b+excluded.b,n=n+excluded.n""",
                (self.day,code,int((ts-self.open)//60),amt if side=="A" else 0,
                 amt if side=="B" else 0,int(side=="A")))

    def bar(self, row, received):
        s = row["code"].removeprefix("US.")
        ts = stamp(row["time_key"])
        if s not in SYMBOLS or ts%60 or ts<self.open or ts+60>min(received-3,self.end):
            return
        key = (s,ts)
        if key in self.loaded:
            return
        o,h,l,c = (positive(row[k]) for k in ("open","high","low","close"))
        if l<=min(o,c)<=max(o,c)<=h:
            self.db.execute("INSERT OR IGNORE INTO bars VALUES(?,?,?,?,?,?,?)",
                            (self.day,s,int((ts-self.open)//60),o,h,l,c))
            self.loaded.add(key)

    def heartbeat(self, calls, received):
        # Require continuous subscription across the whole minute. Do not bridge restarts.
        if self.last is None or not 0<=received-self.last<=25:
            self.since.clear()
        prior = self.last or received
        self.last = received
        self.since = {c:self.since.get(c,received) for c in calls}
        for code,since in self.since.items():
            s,right = owner(code,self.day)
            m = int((received-self.open)//60)-1
            if right=="C" and since<=self.open+60*m and prior<self.open+60*(m+1)<=self.end:
                self.db.execute("INSERT OR IGNORE INTO coverage VALUES(?,?,?,?)",(self.day,s,m,code))

    def evaluate(self):
        day = self.day
        for s in SYMBOLS:
            bars = {m:tuple(v) for m,*v in self.db.execute(
                "SELECT m,o,h,l,c FROM bars WHERE day=? AND s=?",(day,s))}
            if not bars:
                continue
            old = self.db.execute("SELECT event,result FROM signals WHERE day=? AND s=?",(day,s)).fetchone()
            if old and old[1]:
                continue
            if old:
                event = json.loads(old[0])
            else:
                cov = dict(self.db.execute("SELECT m,code FROM coverage WHERE day=? AND s=?",(day,s)))
                flow = {m:(a,b,n) for m,a,b,n in self.db.execute("""
                    SELECT c.m,p.a,p.b,p.n FROM coverage c JOIN pressure p USING(day,code,m)
                    WHERE c.day=? AND c.s=?""",(day,s))}
                allowed = {m for m,code in cov.items() if m+30<(self.end-self.open)/60
                           and all(cov.get(j)==code for j in range(m-34,m+1))}
                event = setup(s,day,bars,flow,allowed)
                if not event:
                    continue
                event["contract"] = cov[event["minute"]]
                self.db.execute("INSERT INTO signals VALUES(?,?,?,?,NULL)",
                                (day,s,event["minute"],json.dumps(event)))
            result = score(event,bars)
            if result["status"]!="UNRESOLVED":
                self.db.execute("UPDATE signals SET result=? WHERE day=? AND s=?",
                                (json.dumps(result),day,s))


def report(db, root):
    frozen = db.execute("SELECT report FROM frozen WHERE id=1").fetchone()
    if frozen:
        data = json.loads(frozen[0])
    else:
        ledger = [dict(json.loads(e),**(json.loads(r) if r else {"status":"UNRESOLVED"}))
                  for e,r in db.execute("SELECT event,result FROM signals ORDER BY day,m,s LIMIT 100")]
        pnl = [v["net_stock_bps"] for v in ledger if v["status"]=="ENTERED"]
        pending = sum(v["status"]=="UNRESOLVED" for v in ledger)
        data = dict(study=STUDY,execution_authorized=False,research_only=True,
                    scope="selected contracts, observed L1, stock returns only",
                    count=len(ledger),unresolved=pending,entries=len(pnl),option_pnl=None,
                    missing=sum(v["status"]=="MISSING_FOLLOWUP" for v in ledger),
                    winners=sum(x>0 for x in pnl),
                    generated=datetime.now(timezone.utc).isoformat(),ledger=ledger,
                    complete=len(ledger)==100 and pending==0 and all(
                        v["status"]!="MISSING_FOLLOWUP" for v in ledger),
                    mean_net_stock_bps=sum(pnl)/len(pnl) if pnl else None)
        if data["complete"]:
            db.execute("INSERT OR IGNORE INTO frozen VALUES(1,?)",(json.dumps(data),))
    db.commit()
    atomic_report(root/RESULT,data)
    return data


class Recorder:
    """Callbacks only enqueue. Processor never calls OpenD."""
    def __init__(self, sdk, ctx, start, end, root=ROOT):
        self.root = root
        self.q = queue.Queue(maxsize=25000)
        self.gaps = queue.Queue(maxsize=100)
        self.next_fill = 0
        self.asked = {}
        self.dropped = self.invalid = self.index = 0
        self.sub = set()
        self.retry = {}
        self.sdk,self.ctx = sdk,ctx
        self.stop = threading.Event()
        self.worker = threading.Thread(target=self.run,args=(start,end),daemon=True)
        class Ticks(sdk.TickerHandlerBase):
            def on_recv_rsp(handler, rsp):
                ret,frame = super().on_recv_rsp(rsp)
                if ret==0:
                    self.put("trade",frame.to_dict("records"))
                return ret,frame
        ctx.set_handler(Ticks())
        self.worker.start()
        from astronaut_chain import run
        self.surface = threading.Thread(target=run,args=(ctx,start,end,root,self.stop),daemon=True)
        self.surface.start()

    def put(self, kind, data):
        try:
            self.q.put_nowait((kind,data,time.time()))
        except queue.Full:
            self.dropped += 1

    def step(self,pairs,active):
        # Use the existing chain selection and book subscriptions. Retry rejected codes.
        st = self.sdk.SubType
        targets = [(st.K_1M,c) for c in pairs]
        targets += [(st.TICKER,opt) for i in (0,1) for pair in pairs.values() for opt in pair[i:i+1]]
        tick = time.monotonic()
        for kind in (st.K_1M, st.TICKER):
            need = [c for k,c in targets if k==kind and (k,c) not in self.sub
                    and tick>=self.retry.get((k,c),0)]
            if need:
                batch = need[:1 if (kind,need[0]) in self.retry else 8]
                ret,_ = self.ctx.subscribe(batch,[kind],is_first_push=False,
                                           subscribe_push=kind==st.TICKER)
                for code in batch:
                    if ret==0:
                        self.sub.add((kind,code))
                        self.retry.pop((kind,code),None)
                    else:
                        self.retry[kind,code] = tick+(180 if len(batch)==1 else 10)
        if tick>=self.next_fill and not self.gaps.empty():
            day,s = self.gaps.get_nowait()
            self.next_fill = tick+30
            ret,frame,_ = self.ctx.request_history_kline("US."+s,start=day,end=day,
                ktype=self.sdk.KLType.K_1M,autype=self.sdk.AuType.NONE,max_count=1000)
            if ret==0:
                self.put("fill",(day,s,frame.to_dict("records")))
        ready = [code for code in pairs if (st.K_1M,code) in self.sub]
        rows = {s:{} for s in SYMBOLS}
        calls = []
        for c,(call,put) in pairs.items():
            rows[c[3:]] = dict(call=call,put=put,bars=c in ready,book=call in active,
                               ticks=(st.TICKER,call) in self.sub,put_ticks=(st.TICKER,put) in self.sub)
            if rows[c[3:]]["ticks"] and call in active:
                calls.append(call)
        self.put("status",(calls,rows,len(self.retry)))
        for _ in range(min(6,len(ready))):
            code = ready[self.index%len(ready)]
            self.index += 1
            ret,frame = self.ctx.get_cur_kline(code,500,ktype=st.K_1M,autype=self.sdk.AuType.NONE)
            if ret==0:
                records = frame.to_dict("records")
                self.put("bar",[r for r in records if r.get("code")==code])

    def run(self,start,end):
        while not self.stop.is_set():
            db = None
            try:
                self.root.mkdir(exist_ok=True,parents=True)
                db = database(self.root/"moomoo-options.sqlite")
                self.process(Session(db,start,end))
            except Exception as exc:
                print("Archive unavailable",type(exc).__name__,str(exc)[:120],flush=True)
                self.stop.wait(10)
            finally:
                if db is not None:
                    db.close()

    def process(self,session):
        db = session.db
        last = due = lost = 0
        rows = {s:{} for s in SYMBOLS}
        denied = 0
        while not self.stop.is_set() or not self.q.empty():
            try:
                kind,data,received = self.q.get(timeout=.5)
            except queue.Empty:
                kind = None
            if self.dropped!=lost:
                session.since.clear()
                session.books.clear()
                lost = self.dropped
            if kind=="status":
                calls,rows,denied = data
                session.heartbeat(calls,received)
            elif kind=="fill":
                day,s,records = data
                self.fill(db,day,s,records,received)
            elif kind:
                for row in data:
                    try:
                        getattr(session,kind)(row,received)
                    except (KeyError,TypeError,ValueError,IndexError,OverflowError):
                        self.invalid += 1
            tick = time.monotonic()
            if tick-last>=1:
                db.commit()
                last = tick
            if tick>=due:
                self.publish(session,rows,denied)
                due = tick+30
        self.publish(session,rows,denied)

    def fill(self,db,day,s,records,received):
        # Only recover stock outcomes for a pre-existing event, never infer missing flow.
        old = db.execute("SELECT event,result FROM signals WHERE day=? AND s=?",(day,s)).fetchone()
        if not old or not old[1] or json.loads(old[1])["status"]!="MISSING_FOLLOWUP":
            return
        event = json.loads(old[0])
        opened = datetime.fromisoformat(day+"T09:30:00").replace(tzinfo=NY)
        past = Session(db,opened,opened.replace(hour=16,minute=0))
        for row in records:
            try:
                if row["code"]=="US."+s and stamp(row["time_key"])>=past.open+60*(event["minute"]+1):
                    past.bar(row,received)
            except (KeyError,ValueError,TypeError,OverflowError):
                self.invalid += 1
        bars = {m:tuple(v) for m,*v in db.execute(
            "SELECT m,o,h,l,c FROM bars WHERE day=? AND s=?",(day,s))}
        outcome = score(event,bars)
        if outcome["status"]!="UNRESOLVED":
            outcome["stock_backfill"]=True
            db.execute("UPDATE signals SET result=? WHERE day=? AND s=?",
                       (json.dumps(outcome),day,s))

    def publish(self,session,rows,denied):
        db = session.db
        session.evaluate()
        # Preserve prior-session missing follow-ups in the first 100, never swap in winners.
        db.execute("UPDATE signals SET result=? WHERE day<? AND result IS NULL",
                   (json.dumps({"status":"MISSING_FOLLOWUP"}),session.day))
        result = report(db,self.root)
        from astronaut_contracts import contract_report
        contract_report(db,self.root,result)
        for event in result["ledger"]:
            if event["status"]=="MISSING_FOLLOWUP":
                key = event["date"],event["symbol"]
                if time.time()>=self.asked.get(key,0) and not self.gaps.full():
                    self.gaps.put_nowait(key)
                    self.asked[key] = time.time()+3600
        view = {s:dict(v,prints=0,classified=0,minutes=0) for s,v in rows.items()}
        for code,count,n in db.execute("SELECT code,count(*),count(side) FROM prints WHERE day=? GROUP BY code",(session.day,)):
            s,_ = owner(code,session.day)
            view[s]["prints"] += count
            view[s]["classified"] += n
        for s,n in db.execute("SELECT s,count(*) FROM coverage WHERE day=? GROUP BY s",(session.day,)):
            view[s]["minutes"] = n
        atomic_report(self.root/STATUS,dict(day=session.day,updated=time.time(),rows=view,
            dropped=self.dropped,invalid=self.invalid,retrying=denied,
            count=result["count"],unresolved=result["unresolved"],missing=result["missing"],
            complete=result["complete"]))
