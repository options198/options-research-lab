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
        self.lock=threading.Lock();self.rows={};self.codes=set();self.active=False;self.last_status="WAITING_FOR_REGULAR_CAPTURE"
    def start(self,codes):
        with self.lock:
            self.codes=set(codes);self.rows={};self.active=True;self.last_status="CAPTURING_RESEARCH_ONLY"
    def observe(self,row):
        code=row.get("code")
        with self.lock:
            if not self.active or code not in self.codes:return
            try:
                received=timestamp(row["received_at"])
                if received>datetime.now(timezone.utc):return
                existing=self.rows.get(code)
                if existing and received<=timestamp(existing["received_at"]):return
                r=copy.deepcopy(row)
                match=re.fullmatch(r"US\.([A-Z.]+)\d{6}[CP]\d+",code)
                r["underlying"]=match.group(1) if match else None
                self.rows[code]=r
            except (KeyError,TypeError,ValueError):return
    def finish(self):
        with self.lock:self.active=False;self.last_status="CAPTURE_ENDED"
    def snapshot(self,at,regular):
        with self.lock:
            rows=[]
            for r in self.rows.values():
                age=(at-timestamp(r["received_at"])).total_seconds()
                bid,ask=r.get("bid"),r.get("ask")
                valid=all(isinstance(v,(int,float)) and not isinstance(v,bool) and isfinite(v) and v>0 for v in (bid,ask)) and bid<ask
                rows.append(dict(r,receipt_age_seconds=round(age,2),recent_receipt=bool(self.active and regular and 0<=age<=10 and valid and not r.get("flags")),spread=round(ask-bid,6) if valid else None,exchange_quote_at=None,quote_authenticated=False,quote_metadata_valid=False,execution_authorized=False))
            return {"status":self.last_status,"active":self.active,"rows":rows,"decision":"PASS","execution_authorized":False,
                    "limitation":"Moomoo local receipt and provider receive times only; no exchange quote timestamp or independent OPRA authentication."}
