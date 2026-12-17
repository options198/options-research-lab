"""Historical research receipt lookup independent of live quote freshness or browser state."""
import hashlib,json
from datetime import date,datetime,timedelta,timezone
from pathlib import Path
from ameiva_integrity import stamp,ET,session_bounds

def window(root,start,end,at,*,limit=500,offset=0):
    start,end,at=map(stamp,(start,end,at))
    if not start<end<=at or end-start>timedelta(days=7) or not 1<=limit<=1000 or offset<0:
        raise ValueError("invalid history window")
    folder=Path(root)/"ameiva_alert_journal";rows=[];invalid=0;scanned=0
    for p in folder.glob("*.json"):
        scanned+=1
        try:
            if p.stat().st_size>100000:raise ValueError("oversized")
            raw=p.read_bytes()
            if hashlib.sha256(raw).hexdigest()!=p.stem:raise ValueError("hash mismatch")
            a=json.loads(raw)
            if a.get("decision")!="PASS" or a.get("execution_authorized") is not False or a.get("status")!="EXAMINE_RESEARCH_ONLY":raise ValueError("not research receipt")
            q=stamp(a["quote_at"]);expiry=stamp(a["valid_until"])
            decision=stamp(a["decision_at"]) if a.get("decision_at") else None
            if q>=expiry or q>at or (decision is not None and not q<=decision<expiry):raise ValueError("invalid chronology")
            # Old receipts contain quote time and validity only. Include any possible
            # overlap, but do not imply the precise time an alert was shown.
            if q<end and expiry>start:
                rows.append(dict(a,journal_id=p.stem,display_status="HISTORICAL_RECEIPT_NOT_AN_ALERT",
                    time_basis="DECISION_TIME_RECORDED" if decision is not None else "QUOTE_VALIDITY_OVERLAP_ONLY"))
        except (OSError,ValueError,KeyError,TypeError,AttributeError,OverflowError):invalid+=1
    rows.sort(key=lambda r:(stamp(r.get("decision_at") or r["quote_at"]),r["journal_id"]))
    page=rows[offset:offset+limit]
    return dict(status="JOURNAL_MISSING" if not folder.is_dir() else "RECEIPTS_FOUND" if rows else "NO_MATCHING_SAVED_RECEIPTS",
                start_at=start.isoformat(),end_at=end.isoformat(),rows=page,matching_receipts=len(rows),
                scanned_files=scanned,invalid_files=invalid,next_offset=offset+limit if offset+limit<len(rows) else None,
                complete_alert_capture_verified=False,decision="PASS",execution_authorized=False,
                limitation="Missing receipts do not prove no alerts were generated. Legacy records lack exact display time.")

def final_two_hours(root,at,day=None,*,limit=500,offset=0):
    at=stamp(at)
    selected=date.fromisoformat(day) if day else at.astimezone(ET).date()
    bounds=session_bounds(selected)
    if day:
        if not bounds or bounds[1]>at:raise ValueError("requested session is not completed")
    else:
        for _ in range(10):
            if bounds and bounds[1]<=at:break
            selected-=timedelta(days=1);bounds=session_bounds(selected)
        else:raise ValueError("no completed session found")
    opened,closed=bounds
    result=window(root,max(opened,closed-timedelta(hours=2)),closed,at,limit=limit,offset=offset)
    return dict(result,session_date=selected.isoformat(),session_timezone="America/New_York")
