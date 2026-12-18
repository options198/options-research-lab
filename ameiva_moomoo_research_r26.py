"""Thread-safe, ephemeral recent receipt view. Never treats receipt time as exchange time."""
import re,threading,copy
from datetime import datetime,timezone
from math import isfinite

def timestamp(s):
    t=datetime.fromisoformat(str(s).replace("Z","+00:00"))
    if t.tzinfo is None:raise ValueError("timestamp needs timezone")
    return t

class ResearchBooks:
    def __init__(self):
        self.capture_id=0;self.lock=threading.Lock();self.rows={};self.codes=set();self.active=False;self.last_status="WAITING_FOR_REGULAR_CAPTURE";self.seen=set();self.acks={};self.require_ack=False;self.discovery={}
    def start(self,codes,require_ack=False):
        with self.lock:
            self.capture_id+=1;self.discovery={}
            self.codes=set(codes);self.rows={c:r for c,r in self.rows.items() if c in self.codes};self.seen=set();self.acks={};self.require_ack=require_ack;self.active=True;self.last_status="CAPTURING_RESEARCH_ONLY"
    def set_discovery(self,value):
        with self.lock:self.discovery=copy.deepcopy(value)
    def set_status(self,status):
        with self.lock:self.last_status=status
    def set_subscription(self,code,accepted):
        with self.lock:self.acks[code]=bool(accepted)
    def observe(self,row):
        code=row.get("code")
        with self.lock:
            if not self.active or code not in self.codes:return
            try:
                received=timestamp(row["received_at"])
                if received>datetime.now(timezone.utc):return
                existing=self.rows.get(code)
                if existing and received<=timestamp(existing["received_at"]):return
                r=copy.deepcopy(row);r["capture_id"]=self.capture_id
                match=re.fullmatch(r"US\.([A-Z.]+)\d{6}[CP]\d+",code)
                r["underlying"]=match.group(1) if match else None
                self.rows[code]=r;self.seen.add(code)
            except (KeyError,TypeError,ValueError):return
    def finish(self,status="CAPTURE_ENDED"):
        with self.lock:self.active=False;self.last_status=status
    def snapshot(self,at,regular):
        with self.lock:
            rows=[]
            for r in self.rows.values():
                age=(at-timestamp(r["received_at"])).total_seconds()
                bid,ask=r.get("bid"),r.get("ask")
                valid=all(isinstance(v,(int,float)) and not isinstance(v,bool) and isfinite(v) and v>0 for v in (bid,ask)) and bid<ask
                rows.append(dict(r,receipt_age_seconds=round(age,2),recent_receipt=bool(self.active and regular and r.get("code") in self.seen and (not self.require_ack or self.acks.get(r.get("code")) is True) and r.get("observation_kind","PUSH_CALLBACK")=="PUSH_CALLBACK" and 0<=age<=10 and valid and not r.get("flags")),spread=round(ask-bid,6) if valid else None,exchange_quote_at=None,quote_authenticated=False,quote_metadata_valid=False,execution_authorized=False))
            return {"status":self.last_status,"active":self.active,"rows":rows,"requested":len(self.codes),"accepted":sum(self.acks.values()),"rejected":sum(not a for a in self.acks.values()),"discovery":copy.deepcopy(self.discovery),"decision":"PASS","execution_authorized":False,
                    "limitation":"Moomoo local receipt and provider receive times only; no exchange quote timestamp or independent OPRA authentication."}
