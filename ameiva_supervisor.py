"""Bounded background jobs; no broker orders or automatic model promotion."""
import json,os,time,threading,hashlib,re
from datetime import datetime,timezone
from pathlib import Path
from ameiva_integrity import stamp,session_class

def now():return datetime.now(timezone.utc)

class Supervisor:
    def __init__(self,root,stop,stagger_seconds=0):
        self.root=Path(root);self.stop=stop;self.lock=threading.Lock();self.jobs={};self.threads={};self.stagger_seconds=max(0,min(float(stagger_seconds),5))
    def status(self):
        with self.lock:return {k:dict(v) for k,v in self.jobs.items()}
    def start(self,name,fn,interval,max_backoff=300):
        if interval<1 or max_backoff<interval:raise ValueError("invalid interval")
        with self.lock:
            if name in self.jobs:raise ValueError("duplicate job")
            delay=self.stagger_seconds*len(self.jobs)
            self.jobs[name]={"state":"STARTING","failures":0,"initial_delay_seconds":delay}
        def loop():
            failures=0
            try:
                if delay and self.stop.wait(delay):return
                while not self.stop.is_set():
                    with self.lock:self.jobs[name].update(state="RUNNING",started_at=now().isoformat())
                    try:
                        result=fn()
                        failures=0
                        with self.lock:self.jobs[name].update(state="WAITING",last_success=now().isoformat(),result=result,failures=0,error=None)
                    except Exception as e:
                        failures+=1
                        with self.lock:self.jobs[name].update(state="BACKOFF",last_failure=now().isoformat(),failures=failures,error=type(e).__name__)
                    if self.stop.wait(min(max_backoff,interval*2**min(failures,8))):break
            finally:
                with self.lock:self.jobs[name]["state"]="STOPPED"
        t=threading.Thread(target=loop,name="ameiva-"+name,daemon=True)
        self.threads[name]=t;t.start()

def moomoo_cycle(root,observer=None):
    """Explicit existing-rights opt-in, raw order books, reconnect on next bounded cycle."""
    if os.environ.get("AMEIVA_MOOMOO_EXISTING_RIGHTS")!="1":return {"status":"OPT_IN_REQUIRED"}
    if session_class(now())!="REGULAR":return {"status":"OUTSIDE_REGULAR_SESSION"}
    codes=[x.strip().upper() for x in os.environ.get("AMEIVA_MOOMOO_CODES","").split(",") if x.strip()]
    if os.environ.get("AMEIVA_MOOMOO_AUTO_DISCOVERY")=="1":
        from ameiva_moomoo_discovery_r23 import discover
        codes=discover(root,now())
        if not codes:return {"status":"WAITING_FOR_DISCOVERED_CONTRACTS"}
    if not 1<=len(codes)<=20 or len(set(codes))!=len(codes) or any(not re.fullmatch(r"US\.[A-Z0-9.]{1,40}",x) for x in codes):raise ValueError("configure actual security codes")
    from ameiva_moomoo_capture_r3 import run
    name=now().strftime("%Y%m%dT%H%M%S_%fZ")
    r=run(codes,Path(root)/"ameiva_raw"/("moomoo_"+name+".jsonl"),60,**({"observer":observer} if observer is not None else {}))
    if r["errors"] or not all(r["subscriptions"].get(c,{}).get("accepted") for c in codes):raise RuntimeError("capture failed")
    return {"status":"RAW_UNVERIFIED","callbacks":r["callbacks"],"complete":False,"authenticated":False}

def persist_alerts(root,alerts,at):
    """Immutable research receipt, not a live signal, never an execution instruction."""
    at=stamp(at);folder=Path(root)/"ameiva_alert_journal";folder.mkdir(parents=True,exist_ok=True)
    n=0
    for a in alerts:
        if a.get("decision")!="PASS" or a.get("execution_authorized") is not False or a.get("status")!="EXAMINE_RESEARCH_ONLY":continue
        if not stamp(a["quote_at"])<=at<stamp(a["valid_until"]):continue
        payload=json.dumps(a,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
        key=hashlib.sha256(payload).hexdigest()
        try:
            with (folder/(key+".json")).open("xb") as f:f.write(payload)
            n+=1
        except FileExistsError:pass
    return n

def alert_history(root,at,limit=30):
    at=stamp(at);rows=[]
    for p in sorted((Path(root)/"ameiva_alert_journal").glob("*.json"),key=lambda x:x.stat().st_mtime_ns,reverse=True)[:max(1,min(limit,100))]:
        try:
            if p.stat().st_size>100000:continue
            raw=p.read_bytes()
            if hashlib.sha256(raw).hexdigest()!=p.stem:continue
            a=json.loads(raw)
            if a.get("decision")!="PASS" or a.get("execution_authorized") is not False or stamp(a["quote_at"])>at:continue
            rows.append(dict(a,journal_id=p.stem,display_status="HISTORICAL_RECEIPT_NOT_AN_ALERT"))
        except (OSError,ValueError,KeyError,TypeError):continue
    return rows


