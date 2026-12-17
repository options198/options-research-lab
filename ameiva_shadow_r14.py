"""Prospective vendor-only stock direction experiment, separate from canonical options research.

Fixed heuristics, no fitted probabilities, no fills, no promotion. Every frozen cohort retains
missing target observations; the later vendor capture is not independent authentication.
"""
import hashlib,json,math,os,tempfile
from collections import Counter,defaultdict
from datetime import timedelta
from pathlib import Path
from statistics import mean
from ameiva_integrity import stamp,session_bounds,session_class,ET

MODELS=("neutral","momentum","relative","gap_reversal")
HORIZON=15

def number(x):
    return isinstance(x,(int,float)) and not isinstance(x,bool) and math.isfinite(x)

def weight(a,b):
    return .6 if a>0 and b>0 else .4 if a<0 and b<0 else .5

def digest(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()

def write_once(path,payload):
    path.parent.mkdir(parents=True,exist_ok=True)
    envelope={"payload":payload,"sha256":digest(payload)}
    tmp=None
    try:
        with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=path.parent,delete=False) as f:
            tmp=Path(f.name);json.dump(envelope,f,allow_nan=False);f.flush();os.fsync(f.fileno())
        os.link(tmp,path)
        return True
    except FileExistsError:return False
    finally:
        if tmp is not None:tmp.unlink(missing_ok=True)

def read(path):
    if path.stat().st_size>2_000_000:raise ValueError("oversized experiment record")
    x=json.loads(path.read_text(encoding="utf-8"))
    if digest(x["payload"])!=x["sha256"]:raise ValueError("experiment hash mismatch")
    return x["payload"]

def cohorts(rows,at):
    at=stamp(at);counts=Counter(r.get("Ticker") for r in rows);groups=defaultdict(dict)
    for r in rows:
        try:
            if counts[r["Ticker"]]!=1:continue
            end=stamp(r["Bar_Time_CT"])+timedelta(minutes=1)
            target=end+timedelta(minutes=HORIZON)
            if end.minute%15 or end.second or end.microsecond or not 0<=(at-end).total_seconds()<=120:continue
            bounds=session_bounds(end.astimezone(ET).date())
            if not bounds or not bounds[0]<end<target<=bounds[1] or not end<=at<target or session_class(at)!="REGULAR":continue
            groups[end][r["Ticker"]]=r
        except (ValueError,KeyError,TypeError,OverflowError):continue
    for end,group in sorted(groups.items()):
        if not {"SPY","QQQ"}<=set(group):continue
        slots=[]
        for sym,r in sorted(group.items()):
            if r.get("Sector")=="MARKET":continue
            bench=group.get("SMH" if r.get("Sector") in ("SEMIS","SEMI_EQUIPMENT") else "QQQ")
            if not bench:continue
            keys=("Price","5m_%","15m_%","Gap_%","Intraday_%")
            if not all(number(r.get(k)) for k in keys) or r["Price"]<=0:continue
            if not all(number(bench.get(k)) for k in ("5m_%","15m_%")):continue
            m5,m15=r["5m_%"],r["15m_%"]
            g,i=r["Gap_%"],r["Intraday_%"]
            probs={"neutral":.5,"momentum":weight(m5,m15),
                   "relative":weight(m5-bench["5m_%"],m15-bench["15m_%"]),
                   "gap_reversal":weight(-g,i)}
            slots.append(dict(symbol=sym,spot=r["Price"],benchmark=bench["Ticker"],weights=probs,
                              input_sha256=digest(r),benchmark_sha256=digest(bench)))
        if slots:
            yield dict(schema="VENDOR_SHADOW_R14",bar_end_at=end.isoformat(),frozen_at=at.isoformat(),
                       target_at=(end+timedelta(minutes=HORIZON)).isoformat(),slots=slots,
                       source="managed Yahoo minute bars; private research",calibrated=False,execution_authorized=False)

def capture(root,rows,frames,at):
    """Called after collection, not on web requests. Exact target bar only, no nearest quote."""
    root=Path(root)/"ameiva_shadow_r14";at=stamp(at);day=at.astimezone(ET).date().isoformat()
    frozen=resolved=0
    for case in cohorts(rows,at):
        key=stamp(case["bar_end_at"]).strftime("%Y%m%dT%H%M%SZ")
        frozen+=write_once(root/"cases"/day/(key+".json"),case)
    # Resolve current-session cases from actual vendor bars available at this capture.
    for path in sorted((root/"cases"/day).glob("*.json")):
        try:
            case=read(path);target=stamp(case["target_at"])
            if not stamp(case["frozen_at"])<target<=at:continue
            dest=root/"outcomes"/day/path.name
            if dest.exists():continue
            end_bar=target-timedelta(minutes=1);results=[]
            for slot in case["slots"]:
                vals=frames.get(slot["symbol"],{}).get(end_bar)
                p=vals[3] if vals is not None else None
                if not number(p) or p<=0:continue
                results.append(dict(symbol=slot["symbol"],target_price=p,bar_sha256=digest(list(vals))))
            # Keep retrying incomplete cases until the session ends; no substitute price.
            if len(results)!=len(case["slots"]):continue
            resolved+=write_once(dest,dict(case_sha256=digest(case),target_at=case["target_at"],
                       captured_at=at.isoformat(),results=results,independently_authenticated=False))
        except (OSError,ValueError,KeyError,TypeError,IndexError):continue
    return {"frozen_cohorts":frozen,"resolved_cohorts":resolved,"execution_authorized":False}

def adaptive_diagnostic(days):
    """Fixed walk-forward policy diagnostic, no live weight or policy changes.
    Complete here means all frozen slots, not all scheduled market opportunities.
    """
    rows=[];history=[]
    for day,d in sorted(days.items()):
        if not d["complete"]:continue
        eligible=[x for x in history if x["last_label"]<d["first_freeze"]]
        if len(eligible)>=20:
            training=eligible[-20:]
            losses={m:mean(x["losses"][m] for x in training) for m in MODELS}
            chosen=min(MODELS,key=lambda m:(losses[m],MODELS.index(m)))
            rows.append(dict(day=day,selected=chosen,training_days=len(training),
                             selected_brier=d["losses"][chosen],neutral_brier=d["losses"]["neutral"]))
        history.append(d)
    drift={}
    if len(history)>=30:
        past=history[-30:-10];recent=history[-10:]
        drift={m:mean(x["losses"][m] for x in recent)-mean(x["losses"][m] for x in past) for m in MODELS}
    return dict(status="WALK_FORWARD_DIAGNOSTIC" if rows else "INSUFFICIENT_COMPLETE_DAYS",
                evaluated_days=len(rows),rows=rows,mean_selected_brier=mean(r["selected_brier"] for r in rows) if rows else None,
                mean_neutral_brier=mean(r["neutral_brier"] for r in rows) if rows else None,
                drift_recent10_minus_prior20=drift,independently_validated=False,promotion_authorized=False,
                limitations=["Selection uses prior complete frozen days with labels available before the next freeze.",
                             "Not a frozen real-time selection policy or full scheduled opportunity cohort."])

def score(root,at):
    """Day-balanced comparison on identical resolved slots, with unresolved cohorts counted."""
    at=stamp(at);root=Path(root)/"ameiva_shadow_r14"
    groups=defaultdict(lambda:defaultdict(list));counts=Counter();meta={};bad_days=set()
    paths=sorted((root/"cases").glob("*/*.json"))
    # Never include a partial oldest day in the adaptive training window.
    if len(paths)>2000:
        boundary=paths[-2000].parent
        paths=[p for p in paths[-2000:] if p.parent!=boundary]
    for path in paths:
        try:
            c=read(path)
            if c["schema"]!="VENDOR_SHADOW_R14" or not stamp(c["bar_end_at"])<=stamp(c["frozen_at"])<stamp(c["target_at"]):raise ValueError("bad chronology")
            end=stamp(c["bar_end_at"]);frozen_at=stamp(c["frozen_at"]);target=stamp(c["target_at"])
            bounds=session_bounds(end.astimezone(ET).date())
            if (target!=end+timedelta(minutes=HORIZON) or end.minute%15 or end.second or end.microsecond
                or not 0<=(frozen_at-end).total_seconds()<=120 or not bounds or not bounds[0]<end<target<=bounds[1]
                or path.stem!=end.strftime("%Y%m%dT%H%M%SZ") or not c["slots"]):raise ValueError("invalid cohort identity")
            if frozen_at>at:continue
            day=path.parent.name
            if stamp(c["bar_end_at"]).astimezone(ET).date().isoformat()!=day:raise ValueError("session mismatch")
            frozen=stamp(c["frozen_at"])
            daymeta=meta.setdefault(day,{"first_freeze":frozen,"last_label":frozen})
            daymeta["first_freeze"]=min(daymeta["first_freeze"],frozen)
            slots=c["slots"];counts["cohorts"]+=1;counts["slots"]+=len(slots)
            out=root/"outcomes"/path.parent.name/path.name
            if not out.exists():counts["unresolved_slots"]+=len(slots);bad_days.add(day);continue
            o=read(out)
            if o["case_sha256"]!=digest(c) or o["target_at"]!=c["target_at"] or not target<=stamp(o["captured_at"]):raise ValueError("unmatched outcome")
            if stamp(o["captured_at"])>at:
                counts["unresolved_slots"]+=len(slots);bad_days.add(day);continue
            daymeta["last_label"]=max(daymeta["last_label"],stamp(o["captured_at"]))
            actual={r["symbol"]:r["target_price"] for r in o["results"]}
            if len(actual)!=len(o["results"]) or len({r["symbol"] for r in slots})!=len(slots) or set(actual)!={r["symbol"] for r in slots}:raise ValueError("incomplete cohort")
            if any(not number(v) or v<=0 for v in actual.values()):raise ValueError("invalid outcome")
            scores=[]
            for r in slots:
                if set(r["weights"])!=set(MODELS) or not number(r["spot"]) or r["spot"]<=0:raise ValueError("invalid frozen forecast")
                if not all(number(p) and 0<=p<=1 for p in r["weights"].values()):raise ValueError("invalid weights")
                y=actual[r["symbol"]]>r["spot"]
                scores.append({m:(r["weights"][m]-y)**2 for m in MODELS})
            for s in scores:
                for m in MODELS:groups[path.parent.name][m].append(s[m])
            counts["resolved_slots"]+=len(slots)
        except (OSError,ValueError,KeyError,TypeError,IndexError):
            counts["invalid_records"]+=1;bad_days.add(path.parent.name)
    metrics={m:mean(mean(d[m]) for d in groups.values()) for m in MODELS} if groups else {}
    days={d:dict(meta[d],complete=d not in bad_days,losses={m:mean(g[m]) for m in MODELS}) for d,g in groups.items()}
    return dict(adaptive_diagnostic=adaptive_diagnostic(days),status="DESCRIPTIVE_VENDOR_SHADOW_ONLY",counts=dict(counts),distinct_days=len(groups),
                day_balanced_brier=metrics,independently_validated=False,adaptive_selection_authorized=False,
                execution_authorized=False,limitations=["Fixed heuristic weights, not calibrated probabilities.",
                "Only complete matched vendor cohorts are scored; missing cohorts retained.",
                "No option premium, fill, corporate-action attestation or independent source validation."])
