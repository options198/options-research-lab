"""Read completed local Moomoo capture envelopes for descriptive health only."""
import hashlib,json
from pathlib import Path
from ameiva_integrity import stamp

def read(root,at):
    base={"status":"MISSING_RAW_CAPTURE","quotes":[],"authenticated":False,"execution_authorized":False}
    try:
        paths=sorted((Path(root)/"ameiva_raw").glob("moomoo_*.jsonl.manifest.json"),reverse=True)
        if not paths:return base
        p=paths[0];rawpath=p.with_suffix("").with_suffix("")
        if p.stat().st_size>100000 or rawpath.stat().st_size>20_000_000:raise ValueError("size limit")
        m=json.loads(p.read_text(encoding="utf-8"));raw=rawpath.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=m["sha256"]:raise ValueError("hash mismatch")
        now=stamp(at);end=stamp(m["end_at"]);start=stamp(m["start_at"])
        if not start<=end<=now:raise ValueError("chronology")
        latest={}
        for line in raw.splitlines():
            r=json.loads(line);t=stamp(r["received_at"]);code=r["code"]
            if code not in m["callbacks"] or not start<=t<=end:raise ValueError("capture identity or chronology")
            if code not in latest or t>stamp(latest[code]["received_at"]):latest[code]=r
        return dict(base,status="RAW_UNVERIFIED_CONTEXT",capture_end_at=end.isoformat(),capture_age_seconds=(now-end).total_seconds(),
                    complete=False,errors=m.get("errors",[]),quotes=[dict(r,context_only=True) for r in latest.values()])
    except (OSError,ValueError,KeyError,TypeError,AttributeError):
        return dict(base,status="INVALID_RAW_CAPTURE")
