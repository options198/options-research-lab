"""Prospective research ledger: freeze hypotheses before exits; no executed or verified P&L claims."""
import ameiva_lab
import hashlib,json,math,os,sqlite3
from pathlib import Path
from datetime import datetime,timezone
from statistics import mean
from ameiva_integrity import option_quote_integrity, session_class

def stamp(x):
    t=datetime.fromisoformat(str(x).replace("Z","+00:00"))
    if t.utcoffset() is None:raise ValueError("aware timestamp required")
    return t.astimezone(timezone.utc)
def number(x):
    if isinstance(x,bool) or not isinstance(x,(int,float)) or not math.isfinite(x):raise ValueError("invalid number")
    return float(x)
def raw(value):return json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def immutable(folder,value):
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    content=raw(value);key=hashlib.sha256(content).hexdigest();path=folder/(key+".json")
    try:
        with path.open("xb") as f:f.write(content)
    except FileExistsError:
        if path.read_bytes()!=content:raise ValueError("content digest conflict")
    return key
def freeze(root,packet,horizon,contract_id,registered_at=None,fee_per_side=.65,slippage_per_share=.01):
    """Only prospective research dossiers, before their target. Never paper fill."""
    at=stamp(registered_at or datetime.now(timezone.utc));decision=stamp(packet["decision_at"])
    if packet.get("data_kind")!="PROSPECTIVE_RESEARCH" or packet.get("decision")!="PASS" or not 0<=(at-decision).total_seconds()<=5:raise ValueError("not a fresh prospective packet")
    if ameiva_lab.missing_evidence(packet):
        raise ValueError("incomplete research evidence")
    h=packet["horizons"][str(horizon)];target=stamp(h["target_at"])
    if at>=target:raise ValueError("target already reached")
    c=next((c for c in h["contracts"] if c["contract_id"]==contract_id),None)
    if not c or c.get("passes_provisional_model_filters") is not True:raise ValueError("not a canonical eligible research candidate")
    q=c["quote"]
    if q.get("contract_id")!=contract_id:
        raise ValueError("quote/contract identity mismatch")
    quote_gate=option_quote_integrity(q,at)
    if not quote_gate["metadata_valid"]:
        reasons=quote_gate["missing_fields"]+quote_gate["invalid_fields"]
        raise ValueError("quote integrity gate: "+",".join(reasons)[:160])
    ask=number(q["ask"]);qt=stamp(q["quote_at"])
    fee=number(fee_per_side);slip=number(slippage_per_share)
    if ask<=0 or not 0<=(at-qt).total_seconds()<=5 or fee<0 or slip<0:raise ValueError("invalid entry evidence")
    case={"schema":"AMEIVA_PROSPECTIVE_R1","registered_at":at.isoformat(),"decision_at":decision.isoformat(),"target_at":target.isoformat(),"symbol":packet["symbol"],"contract_id":contract_id,"horizon":str(horizon),"packet_digest":hashlib.sha256(raw(packet)).hexdigest(),"quote":q,"quote_integrity":quote_gate,"entry_assumption_dollars":100*(ask+slip)+fee,"fee_per_side":fee,"slippage_per_share":slip,"modeled_net_ev":number(c["modeled_net_ev"]),"joint_stress_ev":number(c["joint_stress_ev"]),"status":"REGISTERED_RESEARCH_NOT_FILLED","independent_verification":False}
    return immutable(Path(root)/"ameiva_prospective",case)
def read_cases(root):
    result=[]
    for p in sorted((Path(root)/"ameiva_prospective").glob("*.json")):
        try:
            b=p.read_bytes()
            if hashlib.sha256(b).hexdigest()!=p.stem:continue
            result.append((p.stem,json.loads(b)))
        except (OSError,ValueError):continue
    return result
def evaluate(root,observations,asof=None):
    """Nearest regular-session quote within five seconds of target; missing exits remain visible."""
    at=stamp(asof or datetime.now(timezone.utc));rows=[]
    for key,c in read_cases(root):
        try:
            if stamp(c["registered_at"])>at:continue
            target=stamp(c["target_at"])
            row={"case_id":key,"symbol":c["symbol"],"contract_id":c["contract_id"],"target_at":c["target_at"],"status":"PENDING" if target>at else "MISSING_EXIT","net_hypothetical_pnl":None}
            if target<=at:
                eligible=[]
                for q in observations:
                    try:
                        if q["contract_id"]!=c["contract_id"]:continue
                        qt=stamp(q["quote_at"]);received=stamp(q["captured_at"])
                        offset=(qt-target).total_seconds()
                        if abs(offset)>5 or session_class(qt,0)!="REGULAR" or not qt<=received<=at or (received-qt).total_seconds()>5:continue
                        bid,ask,bid_size,ask_size=map(number,(q["bid"],q["ask"],q["bid_size"],q["ask_size"]))
                        if not 0<=bid<=ask or min(bid_size,ask_size)<1 or not q.get("source_id"):continue
                        eligible.append((abs(offset),qt.isoformat(),bid,ask,q["source_id"],offset))
                    except (KeyError,TypeError,ValueError):continue
                if eligible:
                    nearest=min(x[0] for x in eligible)
                    nearest_quotes={x[1:] for x in eligible if x[0]==nearest}
                else:nearest_quotes=set()
                if len(nearest_quotes)==1:
                    quote_at,bid,ask,source_id,offset=next(iter(nearest_quotes))
                    row.update(status="RESOLVED_HYPOTHETICAL",exit_quote_at=quote_at,
                               target_time_offset_seconds=offset,source_id=source_id,
                               net_hypothetical_pnl=max(0,100*(bid-c["slippage_per_share"]))-c["fee_per_side"]-c["entry_assumption_dollars"])
                elif eligible:row["status"]="AMBIGUOUS_EXIT"
            rows.append(row)
        except (KeyError,TypeError,ValueError):continue
    mature=[r for r in rows if r["status"]!="PENDING"];resolved=[r["net_hypothetical_pnl"] for r in mature if r["status"]=="RESOLVED_HYPOTHETICAL"]
    return {"status":"RESEARCH_ONLY","registered":len(rows),"mature":len(mature),"resolved":len(resolved),"unresolved":len(mature)-len(resolved),"mean_resolved_hypothetical_pnl":mean(resolved) if resolved else None,"independent_profitability_verified":False,"actual_fills":False,"rows":rows,"limitations":["No independent quote authentication or external timestamp attestation.","Resolved-only means may be biased; missing exits remain visible.","Nearest quote within five seconds of target is a hypothetical mark, not a fill or intraperiod path claim."]}

def report(root,at):
    p=Path(root)/"ameiva_validation_observations.json"
    try:
        if p.stat().st_size>20_000_000:raise ValueError("observation file too large")
        observations=json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(observations,list):raise ValueError("invalid observation file")
    except (OSError,ValueError):observations=[]
    # Reuse only an already configured OPRA stream; no feed is enabled or purchased here.
    for _,case in read_cases(root):
        try:
            observations.extend(_ledger_quotes(root,case["contract_id"],case["target_at"],("opra",)))
        except (KeyError,TypeError,ValueError):
            continue
    return evaluate(root,observations,at)


def freeze_forecasts(root,reasoning_report,bundle,registered_at=None):
    """Freeze unconditional, price-only and catalyst distributions before their common target."""
    at=stamp(registered_at or datetime.now(timezone.utc))
    decision=stamp(reasoning_report["decision_at"])
    if reasoning_report.get("data_kind")!="PROSPECTIVE_RESEARCH" or reasoning_report.get("decision")!="PASS":
        raise ValueError("only prospective PASS research reports can be frozen")
    freeze_lag=(at-decision).total_seconds()
    if not 0<=freeze_lag<=30:
        raise ValueError("forecast report is stale or future")
    expected=hashlib.sha256(raw(bundle)).hexdigest()
    if reasoning_report.get("input_sha256")!=expected:
        raise ValueError("forecast input digest mismatch")
    query=bundle.get("query",{})
    if query.get("issuer")!=reasoning_report.get("symbol"):
        raise ValueError("forecast symbol mismatch")
    market=bundle.get("market") or {}
    entry_spot=None
    entry_quote_at=None
    entry_source_id=None
    entry_fingerprint=None
    try:
        quote_at=stamp(market["quote_at"])
        captured_at=stamp(market["captured_at"])
        candidate_spot=number(market["spot"])
        if (candidate_spot>0 and market.get("symbol")==reasoning_report.get("symbol") and
            market.get("quote_verified") is True and market.get("rights_cleared") is True and
            market.get("source_id") and market.get("fingerprint") and
            0<=(decision-quote_at).total_seconds()<=5 and quote_at<=captured_at<=decision):
            entry_spot=candidate_spot
            entry_quote_at=quote_at.isoformat()
            entry_source_id=market["source_id"]
            entry_fingerprint=market["fingerprint"]
    except (KeyError,ValueError,TypeError,OverflowError):
        entry_spot=None
    models={}
    from session_clock import EquitySessionClock
    clock=EquitySessionClock()
    if query.get("horizon_basis")!=clock.basis:
        raise ValueError("forecast horizon basis mismatch")
    for horizon,by_mode in reasoning_report.get("engines",{}).get("historical_forecast",{}).items():
        if str(horizon) not in {str(h) for h in clock.horizons}:
            raise ValueError("unsupported forecast horizon")
        expected_target=clock.end(decision,int(horizon))
        for mode in ("unconditional","price_only","catalyst"):
            wrapped=by_mode.get(mode,{})
            result=wrapped.get("result") or {}
            target=result.get("target_at")
            if target:
                target_at=stamp(target)
                if target_at<=at:
                    raise ValueError("forecast target already reached")
                if target_at!=expected_target:
                    raise ValueError("forecast target does not match exchange clock")
            elif result.get("status")=="RESEARCH_DISTRIBUTION":
                raise ValueError("forecast distribution missing target")
            models.setdefault(str(horizon),{})[mode]={
                "status":result.get("status","MISSING"),
                "reason":result.get("reason"),
                "target_at":target,
                "matched_days":result.get("matched_days"),
                "mean_log_return":result.get("mean_log_return"),
                "up_weight":result.get("up_weight"),
                "log_return_quantiles":result.get("log_return_quantiles"),
                "paths":[{"log_return":p.get("log_return"),"weight":p.get("weight")}
                         for p in result.get("paths",[]) if isinstance(p,dict)],
            }
    if not any(m.get("status")=="RESEARCH_DISTRIBUTION" for by_mode in models.values() for m in by_mode.values()):
        raise ValueError("no prospective forecast distribution to freeze")
    reasoning_hash=hashlib.sha256(raw(reasoning_report)).hexdigest()
    for existing_id,existing in read_forecast_cases(root):
        if existing.get("input_sha256")==expected and existing.get("reasoning_sha256")==reasoning_hash:
            return existing_id
    case={
        "schema":"AMEIVA_FORECAST_FREEZE_R1","registered_at":at.isoformat(),
        "decision_at":decision.isoformat(),"freeze_lag_seconds":round(freeze_lag,3),"symbol":reasoning_report["symbol"],
        "event_id":reasoning_report.get("event_id"),"data_kind":"PROSPECTIVE_RESEARCH",
        "horizon_basis":query.get("horizon_basis"),"entry_spot":entry_spot,
        "entry_quote_at":entry_quote_at,"entry_source_id":entry_source_id,
        "entry_fingerprint":entry_fingerprint,
        "input_sha256":expected,"reasoning_sha256":reasoning_hash,
        "models":models,"baseline_model":"unconditional",
        "status":"FROZEN_RESEARCH_NOT_A_TRADE","decision":"PASS",
        "independent_verification":False,"live_authorized":False,
    }
    return immutable(Path(root)/"ameiva_forecasts",case)


def read_forecast_cases(root):
    result=[]
    for path in sorted((Path(root)/"ameiva_forecasts").glob("*.json")):
        try:
            content=path.read_bytes()
            if hashlib.sha256(content).hexdigest()!=path.stem:
                continue
            result.append((path.stem,json.loads(content)))
        except (OSError,ValueError):
            continue
    return result


def _ledger_quotes(root,symbol,target,feeds):
    path=Path(os.environ.get("NOESIS_LEDGER",str(Path(root)/"noesis_stream.sqlite3")))
    if not path.is_file():
        return []
    start=stamp(target)-timedelta(seconds=5)
    end=stamp(target)+timedelta(seconds=5)
    result=[]
    try:
        uri=path.resolve().as_uri()+"?mode=ro"
        with sqlite3.connect(uri,uri=True,timeout=2) as db:
            rows=db.execute(
                "SELECT feed,received,exchange_at,payload,fingerprint FROM events WHERE symbol=? AND kind='q' AND feed IN ("+
                ",".join("?" for _ in feeds)+") AND exchange_at>=? AND exchange_at<=? ORDER BY exchange_at,seq",
                [symbol,*feeds,start.isoformat(),end.isoformat()]
            ).fetchall()
        for feed,received,exchange_at,payload,fingerprint in rows:
            try:
                p=json.loads(payload)
                result.append({
                    "symbol":symbol,"contract_id":symbol,"quote_at":exchange_at,
                    "captured_at":received,"bid":float(p["bp"]),"ask":float(p["ap"]),
                    "bid_size":float(p["bs"]),"ask_size":float(p["as"]),
                    "source_id":"alpaca:"+feed,"fingerprint":fingerprint,
                    "feed":feed,"independently_authenticated":False,
                })
            except (KeyError,TypeError,ValueError,OverflowError):
                continue
    except (sqlite3.Error,OSError,ValueError):
        return []
    return result


def _forecast_score(model,y):
    q=model.get("log_return_quantiles") or {}
    try:
        q10,q50,q90=(number(q[k]) for k in ("0.1","0.5","0.9"))
        up=number(model["up_weight"])
    except (KeyError,ValueError,TypeError):
        return None
    if not q10<=q50<=q90 or not 0<=up<=1:
        return None
    quantile_loss=lambda forecast,alpha: alpha*(y-forecast) if y>=forecast else (1-alpha)*(forecast-y)
    pinball=sum(quantile_loss(value,alpha) for value,alpha in ((q10,.1),(q50,.5),(q90,.9)))/3
    paths=model.get("paths") or []
    crps=None
    try:
        xs=[number(p["log_return"]) for p in paths]
        weights=[number(p["weight"]) for p in paths]
        if xs and len(xs)==len(weights) and all(w>=0 for w in weights) and abs(sum(weights)-1)<1e-8:
            crps=sum(w*abs(x-y) for x,w in zip(xs,weights))-.5*sum(
                wi*wj*abs(xi-xj) for xi,wi in zip(xs,weights) for xj,wj in zip(xs,weights))
    except (KeyError,ValueError,TypeError):
        crps=None
    return {"median_abs_error":abs(q50-y),"pinball_10_50_90":pinball,
            "direction_correct":(q50>0)==(y>0),"central_80_coverage":q10<=y<=q90,
            "up_brier":(up-(y>0))**2,"crps":crps}


def evaluate_forecasts(root,observations,asof=None):
    """Score frozen model distributions against a single timestamped underlying quote proxy."""
    at=stamp(asof or datetime.now(timezone.utc))
    rows=[]
    for case_id,case in read_forecast_cases(root):
        try:
            if stamp(case["registered_at"])>at:
                continue
            for horizon,models in case.get("models",{}).items():
                available=[m.get("target_at") for m in models.values() if m.get("target_at")]
                if not available:
                    continue
                target=stamp(available[0])
                if any(stamp(x)!=target for x in available):
                    rows.append({"case_id":case_id,"symbol":case["symbol"],"horizon":horizon,"target_at":target.isoformat(),"status":"INCONSISTENT_MODEL_TARGETS"})
                    continue
                candidates=list(observations)
                candidates.extend(_ledger_quotes(root,case["symbol"],target,("iex","sip")))
                eligible=[]
                for q in candidates:
                    try:
                        if q.get("symbol",q.get("contract_id"))!=case["symbol"]:
                            continue
                        qt=stamp(q["quote_at"]);captured=stamp(q["captured_at"])
                        bid,ask,bsize,asize=map(number,(q["bid"],q["ask"],q["bid_size"],q["ask_size"]))
                        offset=(qt-target).total_seconds()
                        if abs(offset)>5 or session_class(qt,0)!="REGULAR" or not qt<=captured<=at:
                            continue
                        if (captured-qt).total_seconds()>5 or not 0<bid<=ask or min(bsize,asize)<1 or not q.get("source_id"):
                            continue
                        eligible.append((abs(offset),qt.isoformat(),bid,ask,q["source_id"],offset))
                    except (KeyError,ValueError,TypeError,OverflowError):
                        continue
                nearest=min((x[0] for x in eligible),default=None)
                unique={x[1:] for x in eligible if x[0]==nearest} if nearest is not None else set()
                base={"case_id":case_id,"symbol":case["symbol"],"horizon":horizon,"target_at":target.isoformat()}
                if not unique:
                    rows.append(dict(base,status="MISSING_OUTCOME_QUOTE",scores={}))
                    continue
                if len(unique)!=1:
                    rows.append(dict(base,status="AMBIGUOUS_OUTCOME_QUOTE",scores={}))
                    continue
                quote_at,bid,ask,source_id,target_offset=next(iter(unique))
                if case.get("entry_spot") is None:
                    rows.append(dict(base,status="MISSING_ENTRY_PRICE",exit_quote_at=quote_at,scores={}))
                    continue
                realized=math.log(((bid+ask)/2)/number(case["entry_spot"]))
                scores={}
                for mode in ("unconditional","price_only","catalyst"):
                    model=models.get(mode,{})
                    if model.get("status")!="RESEARCH_DISTRIBUTION":
                        continue
                    score=_forecast_score(model,realized)
                    if score is not None:
                        scores[mode]=score
                baseline=scores.get("unconditional")
                comparisons={}
                if baseline:
                    for mode in ("price_only","catalyst"):
                        if mode in scores:
                            comparisons[mode]={
                                "beats_unconditional_mae":scores[mode]["median_abs_error"]<baseline["median_abs_error"],
                                "beats_unconditional_pinball":scores[mode]["pinball_10_50_90"]<baseline["pinball_10_50_90"],
                            }
                rows.append(dict(base,status="RESOLVED_HYPOTHETICAL_QUOTE_PROXY",
                                 realized_log_return=realized,exit_quote_at=quote_at,
                                 target_time_offset_seconds=target_offset,
                                 source_id=source_id,scores=scores,vs_unconditional=comparisons,
                                 independent_verification=False,actual_fills=False))
        except (KeyError,ValueError,TypeError,OverflowError):
            continue
    resolved=[r for r in rows if r["status"]=="RESOLVED_HYPOTHETICAL_QUOTE_PROXY"]
    summaries={}
    for mode in ("unconditional","price_only","catalyst"):
        scored=[r["scores"][mode] for r in resolved if mode in r.get("scores",{})]
        summaries[mode]={
            "n":len(scored),
            "mean_median_abs_error":sum(x["median_abs_error"] for x in scored)/len(scored) if scored else None,
            "mean_pinball_10_50_90":sum(x["pinball_10_50_90"] for x in scored)/len(scored) if scored else None,
            "direction_accuracy":sum(x["direction_correct"] for x in scored)/len(scored) if scored else None,
            "central_80_coverage":sum(x["central_80_coverage"] for x in scored)/len(scored) if scored else None,
            "mean_up_brier":sum(x["up_brier"] for x in scored)/len(scored) if scored else None,
            "mean_crps":sum(x["crps"] for x in scored if x["crps"] is not None)/sum(x["crps"] is not None for x in scored) if any(x["crps"] is not None for x in scored) else None,
        }
    common=[r for r in resolved if all(mode in r.get("scores",{}) for mode in ("unconditional","price_only","catalyst"))]
    paired={}
    common_metrics={}
    for mode in ("unconditional","price_only","catalyst"):
        scored=[r["scores"][mode] for r in common]
        common_metrics[mode]={
            "n":len(scored),
            "mean_median_abs_error":sum(x["median_abs_error"] for x in scored)/len(scored) if scored else None,
            "mean_pinball_10_50_90":sum(x["pinball_10_50_90"] for x in scored)/len(scored) if scored else None,
            "direction_accuracy":sum(x["direction_correct"] for x in scored)/len(scored) if scored else None,
        }
    base_common=common_metrics["unconditional"]
    for mode in ("price_only","catalyst"):
        wins_mae=sum(r["scores"][mode]["median_abs_error"]<r["scores"]["unconditional"]["median_abs_error"] for r in common)
        wins_pinball=sum(r["scores"][mode]["pinball_10_50_90"]<r["scores"]["unconditional"]["pinball_10_50_90"] for r in common)
        paired[mode]={
            "n_common":len(common),"median_abs_error_wins":wins_mae,
            "pinball_wins":wins_pinball,
            "mean_median_abs_error_delta":common_metrics[mode]["mean_median_abs_error"]-base_common["mean_median_abs_error"] if common else None,
            "mean_pinball_delta":common_metrics[mode]["mean_pinball_10_50_90"]-base_common["mean_pinball_10_50_90"] if common else None,
        }
    return {
        "status":"RESEARCH_ONLY","registered":len(read_forecast_cases(root)),
        "resolved":len(resolved),"unresolved":len(rows)-len(resolved),
        "models":summaries,"common_sample_count":len(common),
        "common_sample_metrics":common_metrics,"paired_comparisons_vs_unconditional":paired,
        "rows":rows,"baseline":"unconditional",
        "independent_profitability_verified":False,"actual_fills":False,
        "limitations":[
            "Outcome uses a timestamped bid/ask midpoint proxy, not an executable fill.",
            "Local IEX/SIP stream observations are vendor-reported and not independently authenticated.",
            "Nearest regular-session quote within five seconds before or after target is used as a midpoint proxy; missing and ambiguous outcomes remain unresolved.",
            "Comparisons are descriptive until there is a sufficiently large untouched prospective sample.",
        ],
    }


def forecast_report(root,at):
    observations=[]
    path=Path(root)/"ameiva_forecast_observations.json"
    try:
        if path.stat().st_size>20_000_000:
            raise ValueError("forecast observation file too large")
        observations=json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(observations,list):
            raise ValueError("invalid forecast observations")
    except (OSError,ValueError):
        observations=[]
    return evaluate_forecasts(root,observations,at)

if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser(description="Prospective research only, never a paper fill.")
    p.add_argument("--root",required=True)
    p.add_argument("--packet")
    p.add_argument("--horizon")
    p.add_argument("--contract")
    a=p.parse_args()
    if a.packet:
        if not a.horizon or not a.contract:p.error("packet registration requires horizon and contract")
        packet=json.loads(Path(a.packet).read_text(encoding="utf-8"))
        print(freeze(a.root,packet,a.horizon,a.contract))
    else:print(json.dumps(report(a.root,datetime.now(timezone.utc)),indent=2,allow_nan=False))
