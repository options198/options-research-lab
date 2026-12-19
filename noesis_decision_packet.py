"""Evidence-backed contract dossiers. Research only; never an advisory or execution authorization."""
import hashlib
import json
import math
from datetime import datetime,timezone
from pathlib import Path
from ameiva_integrity import option_quote_integrity

VERSION="NOESIS_DECISION_R1"
def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
def finite(x):
    if isinstance(x,bool) or not isinstance(x,(int,float)) or not math.isfinite(x):
        raise ValueError("missing or invalid modeled metric")
    return float(x)
def timestamp(x):
    t=datetime.fromisoformat(str(x).replace("Z","+00:00"))
    if t.utcoffset() is None:raise ValueError("aware timestamp required")
    return t.astimezone(timezone.utc)
def contract_card(row,q,forecast,asof):
    """Use canonical metrics, not a heuristic confidence score or invented price target."""
    paths=row["paths"]
    if not paths:raise ValueError("missing joint scenarios")
    weights=[finite(p["weight"]) for p in paths]
    if any(w<0 for w in weights) or abs(sum(weights)-1)>1e-8:raise ValueError("invalid weights")
    pnl=[finite(p["pnl"]) for p in paths]
    stressed=[finite(p["stress_pnl"]) for p in paths]
    ev=sum(w*p for w,p in zip(weights,pnl))
    if not math.isclose(ev,finite(row["empirical_ev"]),abs_tol=1e-6):raise ValueError("EV reconciliation failed")
    risk=finite(row["full_premium_and_fees_at_risk"])
    if risk<=0:raise ValueError("invalid maximum premium risk")
    ask,bid,k=finite(q["ask"]),finite(q["bid"]),finite(row["strike"])
    if not 0<bid<=ask or q["side"]!=row["side"] or finite(q["strike"])!=k:raise ValueError("quote identity mismatch")
    if q.get("id")!=row["id"]:raise ValueError("contract ID mismatch")
    pop=sum(w for w,p in zip(weights,pnl) if p>0)
    if not math.isclose(pop,finite(row["positive_weight"]),abs_tol=1e-8):raise ValueError("positive weight reconciliation failed")
    adverse=min(paths,key=lambda p:p["pnl"])
    favorable=max(paths,key=lambda p:p["pnl"])
    quote={"contract_id":q["id"],"underlying":q["symbol"],"expiry":q["expires_at"],
           "side":q["side"],"strike":k,"multiplier":q.get("multiplier"),
           "standard_deliverable":q.get("standard_deliverable"),
           "quote_verified":q.get("quote_verified"),"rights_cleared":q.get("rights_cleared"),
           "bid":bid,"ask":ask,"quote_at":q["quote_at"],"captured_at":q.get("captured_at"),
           "source_id":q.get("source_id"),"fingerprint":q.get("fingerprint"),
           "bid_size":q.get("bid_size"),"ask_size":q.get("ask_size"),
           "iv":q.get("iv"),"spread_cost_dollars":100*(ask-bid),
           "independently_authenticated":False}
    quote_gate=option_quote_integrity(quote,asof)
    return {"contract_id":row["id"],"side":row["side"],"strike":k,"expires_at":q["expires_at"],
            "quote":quote,"quote_integrity":quote_gate,"quote_metadata_valid":quote_gate["metadata_valid"],
            "premium_dollars":100*ask,"full_premium_and_fees_at_risk":risk,
            "expiry_breakeven":k+ask if row["side"]=="C" else k-ask,
            "modeled_net_ev":ev,"modeled_return_on_entry":finite(row["empirical_return"]),
            "joint_stress_ev":finite(row["joint_stress_ev"]),"joint_stress_return":finite(row["joint_stress_return"]),
            "execution_stress_ev":sum(w*p for w,p in zip(weights,stressed)),
            "positive_scenario_weight":pop,"probability_calibrated":False,
            "scenario_count":len(paths),"matched_days":forecast.get("matched_days"),
            "p10_return":finite(row["p10_return"]),"p50_return":finite(row["p50_return"]),
            "p90_return":finite(row["p90_return"]),
            "adverse_observed_analog":adverse,"favorable_observed_analog":favorable,
            "rejection_reasons":list(row["rejection_reasons"]),
            "invalidation":"No validated path-dependent exit policy supplied; endpoint scenarios are not stop-loss simulations.",
            "decision":"PASS","client_recommendation_authorized":False}

def build(report,bundle):
    """Transform the canonical reasoner result into comparable per-horizon dossiers."""
    if report["input_sha256"]!=digest(bundle):raise ValueError("input digest mismatch")
    q=bundle["query"]
    if report["symbol"]!=q["issuer"] or timestamp(report["decision_at"])!=timestamp(q["decision_at"]):
        raise ValueError("decision identity mismatch")
    contracts={}
    for c in bundle.get("contracts",[]):
        if c["id"] in contracts:raise ValueError("duplicate contract identity")
        contracts[c["id"]]=c
    horizons={}
    ranks=report.get("engines",{}).get("empirical_contract",{})
    forecasts=report.get("engines",{}).get("historical_forecast",{})
    disagreement=report.get("engines",{}).get("model_disagreement",{})
    for h,wrapped in ranks.items():
        result=wrapped.get("result",{})
        forecast=forecasts.get(h,{}).get("catalyst",{}).get("result",{})
        cards=[];rejected=list(result.get("rejected",[]))
        for row in result.get("ranked",[]):
            try:
                quote=contracts[row["id"]]
                if quote["symbol"]!=q["issuer"]:raise ValueError("quote underlying mismatch")
                if not timestamp(report["decision_at"])<timestamp(result["target_at"])<=timestamp(quote["expires_at"]):raise ValueError("invalid target/expiry chronology")
                cards.append(contract_card(row,quote,forecast,report["decision_at"]))
            except (ValueError,KeyError,TypeError,OverflowError) as exc:
                rejected.append({"id":row.get("id"),"reason":str(exc)})
        cards.sort(key=lambda c:(-c["joint_stress_return"],c["contract_id"]))
        for i,c in enumerate(cards):
            c["comparison_rank_within_horizon"]=i+1
            c["passes_provisional_model_filters"]=not c["rejection_reasons"] and c["modeled_net_ev"]>0 and c["joint_stress_ev"]>0 and c["quote_metadata_valid"]
        model_review=disagreement.get(h,{"status":"MISSING_MODELS"})
        for c in cards:
            c["passes_cross_model_review"]=c["passes_provisional_model_filters"] and model_review.get("status")=="DIRECTIONALLY_ALIGNED" and model_review.get("direction")==({"C":"UP","P":"DOWN"}.get(c["side"]))
        horizons[h]={"model_review":model_review,"status":"MODELED_RESEARCH_ONLY" if any(c.get("passes_cross_model_review") for c in cards) else ("NO_ELIGIBLE_CONTRACTS" if cards else "NO_RANKED_CONTRACTS"),
                     "target_at":result.get("target_at"),"contracts":cards,"rejected":rejected,
                     "forecast_status":forecast.get("status"),"log_return_quantiles":forecast.get("log_return_quantiles")}
    return {"version":VERSION,"symbol":report["symbol"],"event_id":report["event_id"],"decision_at":report["decision_at"],
            "data_kind":report["data_kind"],"input_sha256":report["input_sha256"],"reasoning_sha256":digest(report),
            "questions":report["questions"],"evidence":report["evidence"],"blockers":report["blockers"],
            "stock_intelligence":report.get("engines",{}).get("stock_intelligence",{}),
            "horizons":horizons,"decision":"PASS","paper_fill_authorized":False,"live_authorized":False,
            "client_recommendation_authorized":False,"calibrated":False,
            "limitations":["Research only; no validated profitability.","Contract comparisons are within one horizon, not across horizons.",
              "Scenario weights are not calibrated probabilities. Observed analog extrema are not maximum possible losses.",
              "All premium can be lost. No verified executable exit path or client suitability assessment.",
              "Metadata acceptance does not independently authenticate information."]}

def save_packet(root,packet):
    """Explicit append-only file creation. Duplicate packets do not overwrite."""
    raw=json.dumps(packet,sort_keys=True,separators=(",",":"),allow_nan=False)
    key=hashlib.sha256(raw.encode()).hexdigest()
    folder=Path(root)/"noesis_decisions"
    folder.mkdir(parents=True,exist_ok=True)
    path=folder/(key+".json")
    try:
        with path.open("x",encoding="utf-8") as f:f.write(raw)
    except FileExistsError:
        if path.read_text(encoding="utf-8")!=raw:raise ValueError("journal digest conflict")
    return path

if __name__=="__main__":
    import argparse
    from noesis_reasoning import reason
    p=argparse.ArgumentParser()
    p.add_argument("bundle");p.add_argument("--journal-root",required=True)
    a=p.parse_args()
    bundle=json.loads(Path(a.bundle).read_text(encoding="utf-8"))
    packet=build(reason(bundle),bundle)
    print(save_packet(a.journal_root,packet))
