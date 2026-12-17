"""NOESIS R1: evidence inventory, canonical research orchestration, no execution."""
import hashlib
import json
from event_forecast import event, stamp, forecast
from empirical_contract import research_rank
from session_clock import EquitySessionClock
from ameiva_lab import dated_variance

VERSION = "NOESIS_REASONING_R1"
CATEGORIES = ("historical_price", "intraday", "catalyst_history", "market_regime",
              "sector", "fundamentals", "options_history", "macro", "execution")
QUESTIONS = {
    "event": "What happened?",
    "expectations": "What was expected before publication?",
    "outlook": "What changed in the company's outlook?",
    "priced_in": "How much appears priced in?",
    "analogs": "How did comparable historical events behave?",
    "distribution": "What is the endpoint distribution?",
    "premium": "How do available contracts reprice under modeled scenarios?",
    "net_ev": "Which contracts pass provisional net EV filters?",
}
REQUIRED = ("event", "expectations", "outlook", "priced_in")


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",",":"),
                                     allow_nan=False).encode()).hexdigest()


def evidence_status(item, at, *, expectation_cutoff=None):
    if not isinstance(item, dict):
        return {"status": "MISSING"}
    try:
        for k in ("source_id", "fingerprint", "summary"):
            if not isinstance(item.get(k), str) or not item[k].strip():
                raise ValueError("missing "+k)
        if item.get("public") is not True or item.get("rights_cleared") is not True:
            raise ValueError("public/rights declaration missing")
        observed, available = stamp(item["asof"]), stamp(item["available_at"])
        if not observed <= available <= at:
            raise ValueError("future or inconsistent timestamps")
        if expectation_cutoff is not None and available >= expectation_cutoff:
            raise ValueError("expectation not available before catalyst")
        return {"status":"METADATA_ACCEPTED", "source_id":item["source_id"],
                "fingerprint":item["fingerprint"], "asof":item["asof"],
                "available_at":item["available_at"], "summary":item["summary"]}
    except (KeyError, ValueError, TypeError, AttributeError) as exc:
        return {"status":"REJECTED","reason":str(exc)}


def invoke(fn, *args, **kwargs):
    try:
        return {"invoked":True, "result":fn(*args, **kwargs)}
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
        return {"invoked":True, "result":{"status":"PASS","reason":str(exc)}}


def reason(bundle):
    """Run canonical research engines on an explicit point-in-time input bundle."""
    if bundle.get("data_kind") not in ("SYNTHETIC","HISTORICAL_RECONSTRUCTION","PROSPECTIVE_RESEARCH"):
        raise ValueError("explicit research data kind required")
    query=bundle["query"]
    at,_=event(query)
    clock=EquitySessionClock()
    if query.get("horizon_basis") != clock.basis:
        raise ValueError("session horizon basis required")
    clock.end(at,60)
    report={"version":VERSION,"decision_at":at.isoformat(),"symbol":query["issuer"],
            "event_id":query["id"],"data_kind":bundle["data_kind"],"input_sha256":fingerprint(bundle),
            "decision":"PASS","live_authorized":False,"paper_fill_authorized":False,
            "calibrated":False,"evidence":{},"questions":{},"engines":{},"blockers":[]}
    for key in CATEGORIES:
        result=evidence_status(bundle.get("evidence",{}).get(key),at)
        report["evidence"][key]=result
        if result["status"]!="METADATA_ACCEPTED":
            report["blockers"].append("evidence:"+key)
    for key in REQUIRED:
        result=evidence_status(bundle.get("catalyst",{}).get(key),at,
                               expectation_cutoff=stamp(query["published_at"]) if key=="expectations" else None)
        report["questions"][key]={"question":QUESTIONS[key],**result}
        if result["status"]!="METADATA_ACCEPTED":
            report["blockers"].append("catalyst:"+key)
    rows=bundle.get("history",[])
    forecasts={}
    ranks={}
    market=bundle.get("market")
    contracts=bundle.get("contracts",[])
    for h in clock.horizons:
        forecasts[str(h)]={mode:invoke(forecast,rows,query,h,mode=mode,clock=clock)
                           for mode in ("unconditional","price_only","catalyst")}
        ranks[str(h)]=(invoke(research_rank,rows,query,market,contracts,h,clock=clock,
                                 pricing="american",max_age=5,max_skew=3) if market and contracts else
                        {"invoked":False,"result":{"status":"PASS","reason":"missing_market_or_contracts"}})
    report["engines"]["historical_forecast"]=forecasts
    report["engines"]["empirical_contract"]=ranks
    rv=bundle.get("variance_panel") or bundle.get("variance_history",[])
    report["engines"]["volatility"]=(invoke(dated_variance,rv,at,clock=clock,symbol=query["issuer"]) if rv else
                    {"invoked":False,"result":{"status":"PASS","reason":"missing_variance_history"}})
    dist={h:r["catalyst"]["result"] for h,r in forecasts.items()}
    ready={h:r for h,r in dist.items() if r.get("status")=="RESEARCH_DISTRIBUTION"}
    ranked={h:r["result"] for h,r in ranks.items() if r["result"].get("ranked")}
    report["questions"]["analogs"]={"question":QUESTIONS["analogs"],"status":"RESEARCH_ONLY" if ready else "MISSING",
                                  "matched_days":{h:r["matched_days"] for h,r in ready.items()}}
    report["questions"]["distribution"]={"question":QUESTIONS["distribution"],"status":"RESEARCH_ONLY" if ready else "MISSING",
                                        "horizon_basis":clock.basis,"log_return_quantiles":{h:r["log_return_quantiles"] for h,r in ready.items()}}
    report["questions"]["premium"]={"question":QUESTIONS["premium"],"status":"RESEARCH_ONLY" if ranked else "MISSING",
                                   "ranked_count":{h:len(r["ranked"]) for h,r in ranked.items()}}
    report["questions"]["net_ev"]={"question":QUESTIONS["net_ev"],"status":"UNVALIDATED_MODELED_EV" if ranked else "MISSING",
                                  "research_candidates":{h:r.get("research_candidates",[]) for h,r in ranked.items()}}
    if len(ready)!=len(clock.horizons): report["blockers"].append("incomplete_historical_distributions")
    if not ranked: report["blockers"].append("no_ranked_contracts")
    if not rv or report["engines"]["volatility"]["result"].get("status")=="PASS":
        report["blockers"].append("variance_forecast_unavailable")
    report["blockers"]+=["independent_validation_required","no_live_or_paper_fill_authorization"]
    report["limitations"]=["Metadata checks do not authenticate claims or data rights.",
      "60/390/780 regular trading minutes, not the current session close or two calendar days.",
      "Forecast weights and modeled EV are uncalibrated; no executable exit quotes.",
      "News/SEC, market, and history ingestion are external inputs, not performed here.",
      "Narrative answers are supplied evidence, not autonomous language-model reasoning."]
    return report


if __name__=="__main__":
    import argparse
    from pathlib import Path
    p=argparse.ArgumentParser()
    p.add_argument("bundle")
    p.add_argument("--out",required=True)
    a=p.parse_args()
    result=reason(json.loads(Path(a.bundle).read_text(encoding="utf-8")))
    with Path(a.out).open("x",encoding="utf-8") as f:
        json.dump(result,f,indent=2,allow_nan=False)
