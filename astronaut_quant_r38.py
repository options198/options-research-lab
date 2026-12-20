"""Private deterministic stock research from the existing completed-session cache.

Current vendor reconstructions are NOT historical point-in-time/independently
authenticated samples. Joint-IV, intraday RV, consensus, and contract-value
engines remain gated. No trade authorization or calibrated probabilities.
"""
from datetime import timedelta
from hashlib import sha256
from pathlib import Path
from contextlib import closing
import json, math, sqlite3
import numpy as np
import astronaut_benbsp as ben
import astronaut_learning_r46 as learning
from ameiva_integrity import calendar, stamp
from astronaut_research_cache import SYMBOLS, folder, load, write, read, now, finite
from quant_alpha_library import causal_trend, sector_residual
from volatility_intelligence import _garch, qlike

VERSION="ASTRONAUT_DAILY_QUANT_R38"
LIMITS=["Vendor-adjusted historical reconstruction; not point-in-time verified.",
        "Daily close-return variance is not intraday realized variance or implied volatility.",
        "Historical analog frequencies are uncalibrated; not execution probabilities."]

def digest(x):
    return sha256(json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()

def series(root,symbol,at,row=None):
    if symbol not in SYMBOLS:raise ValueError("symbol outside watchlist")
    x=load(folder(root)/(symbol+".json"));at=stamp(at)
    cap=stamp(x["captured_at"]);bars=x["bars"]
    if cap>at or not 2<=len(bars)<=520:raise ValueError("missing or future capture")
    days=[b["session"] for b in bars]
    cal=calendar()
    expected=[v.date().isoformat() for v in cal.sessions_in_range(days[0],days[-1])]
    if days!=expected or cal.session_close(days[-1]).to_pydatetime()>cap:raise ValueError("incomplete or future series")
    if row and (row["last_session"]!=days[-1] or stamp(row["captured_at"])!=cap or row.get("daily_bars")!=len(bars)):
        raise ValueError("cache generation changed")
    prices=np.asarray([b["close"] for b in bars],float)
    if not np.isfinite(prices).all() or np.any(prices<=0):raise ValueError("invalid closes")
    return dict(symbol=symbol,captured_at=cap.isoformat(),days=days,prices=prices,bars=bars,
                fingerprint=digest({"symbol":symbol,"capture":cap.isoformat(),"bars":bars}))

def daily_variance(prices):
    """Explicit daily-only adaptation using existing GARCH and QLIKE primitives."""
    r=np.diff(np.log(np.asarray(prices,float)))
    if len(r)<100:return {"status":"WARMUP","observations":len(r)}
    # Same daily squared close-return target across both baselines.
    floor=1e-12; v=np.maximum(r*r,floor); ew=float(v[0])
    losses={"EWMA94":[],"MEAN22":[]}
    for i,z in enumerate(v):
        if i>=22 and i>=len(v)-100:
            losses["EWMA94"].append(qlike(float(z),max(ew,floor)))
            losses["MEAN22"].append(qlike(float(z),max(float(np.mean(v[i-22:i])),floor)))
        ew=.94*ew+.06*float(z)
    values={"EWMA94":max(ew,floor),"MEAN22":max(float(np.mean(v[-22:])),floor)}
    try:
        g=_garch(r[-252:])
        if g is not None and math.isfinite(g) and floor<=g<=4:values["GARCH11"]=g
    except (ValueError,ArithmeticError,RuntimeError):pass
    return {"status":"DAILY_CLOSE_VARIANCE_RESEARCH","observations":len(r),"daily_variance":values,
            "annualized_vol_pct":{k:100*math.sqrt(252*x) for k,x in values.items()},
            "one_session_sigma_pct":{k:100*math.sqrt(x) for k,x in values.items()},
            "reconstruction_validation":{"samples":len(losses["EWMA94"]),"mean_qlike":{k:float(np.mean(x)) for k,x in losses.items()},
                                         "label":"Exploratory chronological reconstruction, not independent holdout"},
            "garch_status":"FIT" if "GARCH11" in values else "FIT_UNAVAILABLE","calibrated":False}

def stock_analogs(prices,h):
    """Daily-stock-only matched historical endpoints. No invented IV observations.
    Each selected forward outcome is mature and nonoverlapping within a horizon.
    """
    if h not in (1,5):raise ValueError("unsupported horizon")
    p=np.asarray(prices,float);logp=np.log(p);n=len(p)
    if n<120:return {"status":"WARMUP","horizon_sessions":h,"observations":n}
    def feature(i):
        return [logp[i]-logp[i-5],logp[i]-logp[i-20],float(np.std(np.diff(logp[i-20:i+1]))),
                logp[i]-float(np.mean(logp[i-19:i+1]))]
    # Historical labels end strictly before the latest query observation.
    indices=np.arange(20,n-h-1)
    matrix=np.asarray([feature(i) for i in indices]);q=np.asarray(feature(n-1))
    scale=np.quantile(matrix,.75,axis=0)-np.quantile(matrix,.25,axis=0)
    active=scale>1e-12
    if not active.any():return {"status":"UNSUPPORTED_FEATURE_REGIME","horizon_sessions":h}
    dist=np.sqrt(np.mean(((matrix[:,active]-q[active])/scale[active])**2,axis=1))
    chosen=[]
    for j in np.argsort(dist,kind="stable"):
        i=int(indices[j])
        if dist[j]>2.5:break
        if all(abs(i-k)>=h for k in chosen):chosen.append(i)
        if len(chosen)>=40:break
    if len(chosen)<20:return {"status":"OUT_OF_SUPPORT","horizon_sessions":h,"matched_sessions":len(chosen)}
    labels=np.asarray([logp[i+h]-logp[i] for i in chosen])
    baseline=np.asarray([logp[i+h]-logp[i] for i in range(20,n-h-1,h)])
    qs=np.quantile(labels,[.1,.5,.9])
    return {"status":"STOCK_ANALOG_RESEARCH","horizon_sessions":h,"matched_sessions":len(chosen),"mature_candidates":len(indices),
            "return_quantiles_pct":dict(zip(("p10","p50","p90"),[100*float(np.expm1(x)) for x in qs])),
            "median_log_return":float(qs[1]),"unconditional_median_log_return":float(np.median(baseline)),
            "historical_up_fraction":float(np.mean(labels>0)),"calibrated":False,
            "basis":"Completed adjusted closes; current reconstructed vintage; no joint IV or catalyst labels."}

def compute(root,row,at):
    at=stamp(at);s=row["symbol"];data=series(root,s,at,row);p=data["prices"];cal=calendar()
    cap=data["captured_at"];bars=[]
    for day,close in zip(data["days"][-100:],p[-100:]):
        bars.append({"end_at":cal.session_close(day).to_pydatetime().isoformat(),"available_at":cap,"close":float(close)})
    trend=causal_trend(bars,at)
    if trend.get("status")=="RESEARCH":
        trend={**trend,"trend_spread_pct":100*float(np.expm1(trend["trend_spread"])),
               "distance_to_trend_pct":100*float(np.expm1(trend["residual"]))}
    benchmark=row.get("benchmark");benchmark_cap=None;relative={"status":"WAITING_FOR_ALIGNED_BENCHMARK"}
    if benchmark and benchmark!=s:
        try:
            bench=series(root,benchmark,at)
            benchmark_cap=bench["captured_at"]
            if bench["days"][-1]==data["days"][-1]:
                bmap=dict(zip(bench["days"],bench["prices"]))
                aligned=[(x,bmap[d]) for d,x in zip(data["days"],p) if d in bmap]
                if len(aligned)>=22:
                    pair=np.asarray(aligned[-253:])
                    result=sector_residual(np.diff(np.log(pair[:,0])),np.diff(np.log(pair[:,1])))
                    relative={"status":"ALIGNED_BETA_RESIDUAL","benchmark":benchmark,"aligned_returns":len(pair)-1,
                              **result,"latest_residual_pct":100*float(np.expm1(result["residual"]))}
        except (ValueError,KeyError,TypeError,ArithmeticError):pass
    elif benchmark==s:relative={"status":"SELF_BENCHMARK"}
    vol=daily_variance(p);analogs={str(h):stock_analogs(p,h) for h in (1,5)}
    complete=any(x.get("status") in ("RESEARCH","DAILY_CLOSE_VARIANCE_RESEARCH","STOCK_ANALOG_RESEARCH","ALIGNED_BETA_RESIDUAL")
                 for x in (trend,relative,vol,*analogs.values()))
    return {"symbol":s,"version":VERSION,"status":"MODELS_COMPUTED" if complete else "WARMUP",
            "computed_at":at.isoformat(),"daily_captured_at":cap,"last_session":data["days"][-1],
            "history_fingerprint":data["fingerprint"],"benchmark":benchmark,"benchmark_captured_at":benchmark_cap,
            "observations":len(p),"trend":trend,"relative_strength":relative,"volatility":vol,
            "benbsp":ben.analyze(data,relative),"analogs":analogs,"gated_engines":{"joint_return_iv":"REQUIRES_POINT_IN_TIME_IV_LABELS",
            "full_intraday_rv":"REQUIRES_VERIFIED_OVERNIGHT_AND_INTRADAY_RV",
            "catalyst_surprise":"REQUIRES_PRE_EVENT_EXPECTATIONS_AND_REACTION",
            "option_premium_residual":"REQUIRES_VERIFIED_CONTRACT_QUOTES_AND_INDEPENDENT_VOL_REFERENCE",
            "empirical_contract":"REQUIRES_MATURE_JOINT_RETURN_IV_AND_VALID_QUOTES",
            "ensemble_calibration":"REQUIRES_MATURE_INDEPENDENT_COMMON_SLOTS"},
            "limits":LIMITS,"decision":"PASS","execution_authorized":False,"calibrated":False}

def db_path(root):return folder(root)/"quant_prospective.sqlite"
def database(root):
    p=db_path(root);p.parent.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(p,timeout=3)
    db.executescript("""create table if not exists frozen(symbol text,version text,basis text,target text,created_at text,payload text,primary key(symbol,version,target));
    create table if not exists resolved(symbol text,version text,target text,resolved_at text,actual_log_return real,source_fingerprint text,primary key(symbol,version,target));""")
    return db

def track(root,model,at):
    """Freeze only pre-target-open forecasts, settle only from actual later captures."""
    at=stamp(at);s=model["symbol"];data=series(root,s,at)
    prices=dict(zip(data["days"],data["prices"]));cal=calendar();basis=model["last_session"]
    with closing(database(root)) as db:
        ben.track(db,model,data,at,cal)
        learning.track(root,db,model,data,at,cal)
        for version,previous,target,created in db.execute("select version,basis,target,created_at from frozen where symbol=? and target<=? and not exists(select 1 from resolved where resolved.symbol=frozen.symbol and resolved.version=frozen.version and resolved.target=frozen.target)",(s,data["days"][-1])):
            if previous in prices and target in prices and stamp(created)<cal.session_open(target).to_pydatetime() and stamp(data["captured_at"])>=cal.session_close(target).to_pydatetime():
                actual=float(np.log(prices[target]/prices[previous]))
                db.execute("insert or ignore into resolved values(?,?,?,?,?,?)",(s,version,target,at.isoformat(),actual,data["fingerprint"]))
        target=cal.next_session(basis).date().isoformat()
        if model["history_fingerprint"]==data["fingerprint"] and cal.session_close(basis).to_pydatetime()<=at<cal.session_open(target).to_pydatetime():
            a=model["analogs"]["1"];v=model["volatility"].get("daily_variance",{})
            if a.get("status")=="STOCK_ANALOG_RESEARCH" or v:
                payload={"source_fingerprint":model["history_fingerprint"],"captured_at":model["daily_captured_at"],
                         "median_log_return":a.get("median_log_return"),"unconditional_median_log_return":a.get("unconditional_median_log_return"),
                         "variance":v,"decision":"PASS","calibrated":False}
                db.execute("insert or ignore into frozen values(?,?,?,?,?,?)",(s,VERSION,basis,target,at.isoformat(),json.dumps(payload,allow_nan=False)))
        db.commit()

def ledger(root,at):
    p=db_path(root);base={"frozen":0,"resolved":0,"return_mae":{},"variance_qlike":{},"independently_verified":False,"execution_authorized":False}
    if not p.exists():return base
    at=stamp(at).isoformat()
    try:
        with closing(sqlite3.connect(p.resolve().as_uri()+"?mode=ro",uri=True,timeout=1)) as db:
            base["benbsp"]=ben.report(db,at)
            base["learning"]=learning.report(db,at)
            base["frozen"]=db.execute("select count(*) from frozen where created_at<=? and version=?",(at,VERSION)).fetchone()[0]
            mae={};losses={}
            for payload,actual in db.execute("select f.payload,r.actual_log_return from frozen f join resolved r on f.symbol=r.symbol and f.version=r.version and f.target=r.target where f.created_at<=? and r.resolved_at<=? and f.version=?",(at,at,VERSION)):
                base["resolved"]+=1;x=json.loads(payload)
                if x.get("median_log_return") is not None:
                    for k,v in (("analog",x["median_log_return"]),("unconditional",x["unconditional_median_log_return"]),("zero",0.)):
                        mae.setdefault(k,[]).append(abs(actual-v))
                for k,v in x.get("variance",{}).items():
                    losses.setdefault(k,[]).append(qlike(max(actual*actual,1e-12),v))
            base["return_mae"]={k:{"n":len(v),"mean_log_return_error":float(np.mean(v))} for k,v in mae.items()}
            base["variance_qlike"]={k:{"n":len(v),"mean_qlike":float(np.mean(v))} for k,v in losses.items()}
    except (sqlite3.Error,ValueError,KeyError,TypeError,ArithmeticError):base["status"]="LEDGER_UNAVAILABLE"
    return base

def coverage(rows):
    expected={"trend":"RESEARCH","relative_strength":"ALIGNED_BETA_RESIDUAL",
              "volatility":"DAILY_CLOSE_VARIANCE_RESEARCH","analog_1":"STOCK_ANALOG_RESEARCH",
              "analog_5":"STOCK_ANALOG_RESEARCH"}
    matrix={}
    for symbol in SYMBOLS:
        row=rows.get(symbol,{})
        cell={k:row.get(k,{}).get("status","MISSING") for k in ("trend","relative_strength","volatility")}
        for h in ("1","5"):
            cell["analog_"+h]=row.get("analogs",{}).get(h,{}).get("status","MISSING")
        cell.update(row.get("gated_engines",{}))
        cell["benbsp"]=row.get("benbsp",{}).get("status","MISSING")
        matrix[symbol]=cell
    counts={k:sum(c[k]==v for c in matrix.values()) for k,v in expected.items()}
    complete=sum(all(c[k]==v or (k=="relative_strength" and c[k]=="SELF_BENCHMARK")
                     for k,v in expected.items()) for c in matrix.values())
    counts["benbsp"]=sum(c["benbsp"]==ben.READY for c in matrix.values())
    return dict(by_symbol=matrix,computed_by_engine=counts,complete_daily=complete)


def read_models(root,at,cache=None):
    at=stamp(at);cache=cache if cache is not None else read(root,at)
    doc=load(folder(root)/"quant_models.json",2_000_000)
    daily={r["symbol"]:r for r in cache["rows"] if r["status"]=="COMPLETED_SESSION_CONTEXT"}
    rows={}
    for s,r in doc.get("rows",{}).items():
        try:
            if s in daily and s==r["symbol"] and r["version"]==VERSION and r["daily_captured_at"]==daily[s]["captured_at"] and r["last_session"]==daily[s]["last_session"] and stamp(r["computed_at"])<=at:
                bench=daily.get(r.get("benchmark"))
                if bench and bench["symbol"]!=s and r.get("benchmark_captured_at")!=bench["captured_at"]:continue
                b=r.get("benbsp")
                if b is not None and (not isinstance(b,dict) or b.get("version")!=ben.VERSION or
                    b.get("symbol")!=s or b.get("session")!=r["last_session"] or
                    b.get("history_fingerprint")!=r.get("history_fingerprint")):continue
                rows[s]=r
        except (KeyError,TypeError,ValueError):pass
    return {"coverage":coverage(rows),"expected":len(SYMBOLS),"computed":sum(r["status"]=="MODELS_COMPUTED" for r in rows.values()),"rows":rows,
            "status":"MODELS_COMPUTED" if rows else "WAITING_FOR_DAILY_MODELS","attempts":doc.get("attempts",{}),
            "decision":"PASS","execution_authorized":False}

def cycle(root,at=None,batch=2,clock=now):
    at=stamp(at or clock());cache=read(root,at)
    path=folder(root)/"quant_models.json";doc=load(path,2_000_000);rows=doc.setdefault("rows",{});attempts=doc.setdefault("attempts",{})
    ready=[r for r in cache["rows"] if r["status"]=="COMPLETED_SESSION_CONTEXT"]
    current={r["symbol"]:r for r in ready}
    ready.sort(key=lambda x:(attempts.get(x["symbol"],{}).get("at",""),SYMBOLS.index(x["symbol"])))
    processed=0
    for item in ready:
        if processed>=batch:break
        s=item["symbol"];prior=rows.get(s,{})
        bench=current.get(item.get("benchmark"),{})
        benchmark_changed=bool(bench and bench["symbol"]!=s and prior.get("benchmark_captured_at")!=bench["captured_at"] and prior.get("relative_strength",{}).get("status")!="SELF_BENCHMARK")
        unchanged=prior.get("benbsp",{}).get("version")==ben.VERSION and prior.get("version")==VERSION and prior.get("daily_captured_at")==item["captured_at"] and not benchmark_changed
        last=attempts.get(s,{})
        if unchanged and last.get("status")=="COMPLETE" and last.get("learning_version")==learning.VERSION:continue
        if last.get("at") and (at-stamp(last["at"])).total_seconds()<30:continue
        processed+=1
        try:
            model=compute(root,item,stamp(clock()));rows[s]=model
            from astronaut_recovery_r39 import freeze
            track(root,model,stamp(clock()))
            freeze(folder(root),model)
            attempts[s]={"at":stamp(clock()).isoformat(),"status":"COMPLETE","journaled_r39":True,"learning_version":learning.VERSION}
        except Exception as exc:
            attempts[s]={"at":stamp(clock()).isoformat(),"status":"FAILED_"+type(exc).__name__}
        write(path,doc)
    out=read_models(root,clock())
    return {k:v for k,v in out.items() if k!="rows"}
