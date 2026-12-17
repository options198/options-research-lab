"""Bounded local scanner-history inventory. Counts are not performance or verified fills."""
import csv,os,math,json,tempfile
from collections import Counter
from datetime import timedelta,datetime,timezone
from pathlib import Path
from ameiva_integrity import stamp,session_bounds,ET

def audit(path,at):
    path=Path(path);at=stamp(at)
    before=path.stat()
    if before.st_size>64*1024*1024:return {"status":"FILE_ABOVE_AUDIT_LIMIT"}
    counts=Counter();unique={};conflicts=set();sessions=set();symbols=set();bounds_by_day={}
    with path.open(encoding="utf-8-sig",newline="") as f:
        reader=csv.DictReader(f)
        fields=reader.fieldnames or []
        if len(set(fields))!=len(fields) or not {"Ticker","Bar_Time_CT","Price"}<=set(fields):return {"status":"UNSUPPORTED_SCHEMA"}
        for r in reader:
            counts["rows"]+=1
            if counts["rows"]>300_000:return {"status":"ROW_LIMIT"}
            try:
                t=stamp(r["Bar_Time_CT"]);p=float(r["Price"]);symbol=r["Ticker"]
                if not symbol or not math.isfinite(p) or p<=0 or t+timedelta(minutes=1)>at or t.second or t.microsecond:raise ValueError("invalid row")
                day=t.astimezone(ET).date()
                if day not in bounds_by_day:bounds_by_day[day]=session_bounds(day)
                bounds=bounds_by_day[day]
                if not bounds or not bounds[0]<=t<t+timedelta(minutes=1)<=bounds[1]:counts["outside_regular"]+=1;continue
                key=(symbol,t)
                if key in unique:
                    if unique[key]==p:counts["repeated_same_price"]+=1
                    else:conflicts.add(key)
                else:unique[key]=p
                symbols.add(symbol);sessions.add(t.astimezone(ET).date())
            except (ValueError,TypeError,KeyError,OverflowError):counts["invalid"]+=1
    after=path.stat()
    if (before.st_size,before.st_mtime_ns)!=(after.st_size,after.st_mtime_ns):return {"status":"FILE_CHANGED_DURING_AUDIT"}
    clean={k:v for k,v in unique.items() if k not in conflicts}
    pairs=Counter()
    for (s,t),p in clean.items():
        for h in (5,15,30,60):
            target=t+timedelta(minutes=h)
            if target.astimezone(ET).date()==t.astimezone(ET).date() and (s,target) in clean:pairs[str(h)]+=1
    return dict(status="DEVELOPMENT_INVENTORY_ONLY",asof=at.isoformat(),file=path.name,bytes=before.st_size,
                counts=dict(counts),unique_regular_keys=len(unique),conflicting_keys=len(conflicts),usable_price_keys=len(clean),
                distinct_sessions=len(sessions),distinct_symbols=len(symbols),exact_endpoint_pairs=dict(pairs),
                capture_chronology_verified=False,independently_authenticated=False,training_authorized=False,
                execution_authorized=False,limitations=["Counts may include overlapping observations, not independent opportunities.",
                "Endpoint pairs are availability counts, not predictions, returns or trading performance.",
                "No point-in-time capture chronology or historical options quotes established."])

def cycle(root,at=None):
    root=Path(root);at=at or datetime.now(timezone.utc)
    candidates=[root/"ameiva_market_history.csv",root/"noesis_market_history.csv"]
    path=next((p for p in candidates if p.is_file()),None)
    if path is None:return {"status":"MISSING_LOCAL_HISTORY"}
    result=audit(path,at)
    tmp=None
    try:
        with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=root,delete=False) as f:
            tmp=Path(f.name);json.dump(result,f,allow_nan=False)
        os.replace(tmp,root/"ameiva_history_audit.json")
    finally:
        if tmp is not None:tmp.unlink(missing_ok=True)
    return result
