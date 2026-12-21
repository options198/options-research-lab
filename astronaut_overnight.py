"""Session-scoped, local-only historical review checkpoints."""
import json
import os
from pathlib import Path
import threading
import time
from datetime import datetime, timezone
from astronaut_opend import NY


def session(at):
    from ameiva_integrity import session_bounds
    bounds=session_bounds(at.astimezone(NY).date())
    return bool(bounds and bounds[0]<=at<bounds[1])


def valid(c,entry,target):
    try:
        r=entry["receipt"]
        key="daily_"+c[3:]
        evidence=r["inputs"][key]
        return (entry["session"]==target==evidence["last_session"] and evidence["symbol"]==c
                and key in r["cited"] and r["model"]=="qwen3:4b-instruct" and r["tokens"]>0
                and len(r["input_hash"])==64 and bool(entry["answer"].strip()))
    except (KeyError,TypeError,AttributeError):
        return False


class Checkpoint:
    def __init__(self,target,root=None):
        self.target=target
        self.path=(root or Path.home())/"AstronautData"/"overnight"/(target+".json")

    def restore(self,codes):
        try:
            data=json.loads(self.path.read_text(encoding="utf8"))
            return {c:data[c] for c in codes if c in data and valid(c,data[c],self.target)}
        except (OSError,ValueError,TypeError):
            return {}

    def save(self,reviews):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        tmp=self.path.with_suffix(f".{os.getpid()}.tmp")
        tmp.write_text(json.dumps(reviews,allow_nan=False,indent=2),encoding="utf8")
        os.replace(tmp,self.path)


def refresh(brain):
    # Isolate historical backfill from the main terminal's cache writers.
    scratch=Path.home()/"AstronautData"/"nightly_cache"
    while True:
        delay=30
        try:
            from astronaut_research_cache import expected,cycle as collect
            from astronaut_quant_r38 import read_models,cycle as compute
            at=datetime.now(timezone.utc)
            target=expected(at)
            if not target:
                raise ValueError("calendar unavailable")
            primary=read_models(Path.home(),at)["rows"]
            models={**read_models(scratch,at)["rows"],**{s:r for s,r in primary.items() if r.get("status")=="MODELS_COMPUTED"}}
            daily={s:dict(date=at.astimezone(NY).date(),session=target,analogs=r["analogs"])
                   for s,r in models.items() if r.get("symbol")==s and r.get("last_session")==target
                   and r.get("status")=="MODELS_COMPUTED" and "US."+s in brain.codes}
            if brain.checkpoint is None or brain.checkpoint.target!=target:
                cp=Checkpoint(target)
                brain.closed_reviews=cp.restore(brain.codes)
                brain.checkpoint=cp
            brain.daily=daily
            brain.daily_status=f"{len(daily)} for {target}"
            if len(daily)<len(brain.codes) and not session(at):
                collect(scratch,batch=3)
                compute(scratch,batch=5)
                delay=12
            else:
                delay=60
        except Exception as exc:
            brain.daily_status="refresh error "+type(exc).__name__
        time.sleep(delay)


def start(brain):
    threading.Thread(target=refresh,args=(brain,),daemon=True).start()
    brain.worker.start()
