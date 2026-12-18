"""Bridge independently attested, exact OPRA observation records to research models.

Not a new feed or a source of attestations. Never manufactures a timestamp, IV,
deliverable, spot, rights or history. Does not write canonical bundles or alerts.
"""
from collections import Counter
from datetime import datetime,timezone
from math import isfinite
import hashlib,json
from ameiva_integrity import stamp,session_class,option_quote_integrity

SOURCE="alpaca_opra_stream"
def fingerprint(feed,symbol,received,exchange,payload):
    # Bind attestation to the actual raw ledger event, including chronology.
    row={"feed":feed,"contract_id":symbol,"received_at":stamp(received).isoformat(),
         "exchange_at":stamp(exchange).isoformat(),"payload":payload}
    return "sha256:"+hashlib.sha256(json.dumps(row,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
def base(status,at):
    return {"status":status,"asof":at.isoformat(),"matched":0,"rejected":{},"horizons":{},
            "decision":"PASS","execution_authorized":False,"calibrated":False,"independently_authenticated":False}
def match(bundle,stream,at):
    out=base("MISSING_PROSPECTIVE_BUNDLE",at)
    if session_class(at)!="REGULAR":return dict(out,status="OUTSIDE_REGULAR_SESSION"),[]
    if not isinstance(bundle,dict) or bundle.get("data_kind")!="PROSPECTIVE_RESEARCH":return out,[]
    try:
        query=bundle["query"];decision=stamp(query["decision_at"]);issuer=query["issuer"]
        if not 0<=(at-decision).total_seconds()<=5 or session_class(decision)!="REGULAR":
            return dict(out,status="STALE_OR_FUTURE_DECISION"),[]
        out.update(symbol=issuer,decision_at=decision.isoformat())
        if not isinstance(bundle.get("market"),dict) or not bundle.get("history"):
            return dict(out,status="MISSING_MARKET_OR_MATURE_ANALOGS"),[]
        contracts=bundle.get("contracts",[])
        if not isinstance(contracts,list) or len(contracts)>1000:return dict(out,status="INVALID_CONTRACT_SET"),[]
        by_id={}
        for r in stream.get("quotes",[]):
            if r.get("feed")=="opra":by_id.setdefault(r.get("contract_id"),[]).append(r)
        duplicate=Counter(c.get("id") for c in contracts if isinstance(c,dict))
        accepted=[];reject=Counter()
        for c in contracts:
            try:
                if not isinstance(c,dict):raise ValueError("invalid_contract")
                cid=c["id"]
                if duplicate[cid]!=1 or c.get("symbol")!=issuer:raise ValueError("duplicate_or_issuer_mismatch")
                rows=by_id.get(cid,[])
                if len(rows)!=1:raise ValueError("missing_or_duplicate_opra")
                r=rows[0]
                if r.get("status")!="RECENT_REPORTED_OPRA_UNVERIFIED" or r.get("recent") is not True:raise ValueError("opra_not_fresh")
                gate=option_quote_integrity(dict(c,underlying=c["symbol"]),decision)
                if not gate["metadata_valid"]:raise ValueError("metadata_"+gate["status"])
                if c.get("source_id")!=SOURCE or c.get("fingerprint")!=r.get("fingerprint") or not r.get("fingerprint"):raise ValueError("attestation_fingerprint_mismatch")
                if stamp(c["quote_at"])!=stamp(r["exchange_at"]) or stamp(c["captured_at"])!=stamp(r["received_at"]):raise ValueError("quote_chronology_mismatch")
                if not stamp(r["exchange_at"])<=stamp(r["received_at"])<=decision:raise ValueError("future_capture")
                for k in ("bid","ask","bid_size","ask_size"):
                    if isinstance(c[k],bool) or not isinstance(c[k],(float,int)) or not isfinite(c[k]) or c[k]!=r[k]:raise ValueError("quote_value_mismatch")
                if c.get("quote_verified") is not True or c.get("rights_cleared") is not True or c.get("standard_deliverable") is not True:
                    raise ValueError("external_attestation_missing")
                if c.get("iv_valid") is not True or c.get("exercise_style")!="american" or c.get("discrete_dividend_risk") is not False:
                    raise ValueError("missing_model_metadata")
                accepted.append(c)
            except (ValueError,TypeError,KeyError,OverflowError) as exc:
                reason=str(exc) if isinstance(exc,ValueError) else type(exc).__name__
                reject[reason[:100]]+=1
        return dict(out,status="EXACT_METADATA_RECONCILED" if accepted else "NO_RECONCILED_CONTRACTS",matched=len(accepted),rejected=dict(reject)),accepted
    except (ValueError,TypeError,KeyError,OverflowError):return dict(out,status="INVALID_BUNDLE"),[]

def run(bundle,stream,at,ranker=None):
    audit,contracts=match(bundle,stream,at)
    if not contracts:return audit
    from session_clock import EquitySessionClock
    if ranker is None:
        from empirical_contract import research_rank
        ranker=research_rank
    clock=EquitySessionClock()
    for h in clock.horizons:
        try:
            result=ranker(bundle["history"],bundle["query"],bundle["market"],contracts,h,clock=clock,pricing="american",max_age=5,max_skew=3)
            ranked=result.get("ranked",[])
            audit["horizons"][str(h)]={"status":result.get("status"),"ranked_count":len(ranked),
                "forecast_status":result.get("forecast",{}).get("status"),
                "rejected_count":len(result.get("rejected",[])),
                "rows":[{"contract_id":x["id"],"net_ev":x.get("empirical_ev"),"stress_ev":x.get("joint_stress_ev"),
                         "full_premium_risk":x.get("full_premium_and_fees_at_risk"),"rejections":x.get("rejection_reasons",[])}
                        for x in ranked[:10]]}
        except (ValueError,TypeError,KeyError,OverflowError) as exc:
            audit["horizons"][str(h)]={"status":"MODEL_BLOCKED","reason":type(exc).__name__}
    audit["status"]="MODELED_RESEARCH_ONLY" if any(x.get("ranked_count",0) for x in audit["horizons"].values()) else "RECONCILED_MODELS_BLOCKED"
    return audit

class BridgeWorker:
    def __init__(self,root):
        self.root=root;self.last_signature=None;self.last_result=None
    def cycle(self):
        at=datetime.now(timezone.utc)
        if session_class(at)!="REGULAR":return base("OUTSIDE_REGULAR_SESSION",at)
        from ameiva_stream_status import read
        stream=read(self.root,at)
        recent=[r for r in stream.get("quotes",[]) if r.get("status")=="RECENT_REPORTED_OPRA_UNVERIFIED"]
        if not recent:return base("NO_RECENT_TIMESTAMPED_OPRA",at)
        from noesis_workspace import read_evidence_bundle
        bundle,status=read_evidence_bundle(self.root)
        if not bundle:return dict(base("MISSING_PROSPECTIVE_BUNDLE",at),bundle_status=status["status"])
        # Reconcile the cohort actually observed by the frozen original decision,
        # not a newer quote that arrived after it. Never rebase the decision.
        try:decision=stamp(bundle["query"]["decision_at"])
        except (ValueError,TypeError,KeyError):return base("INVALID_BUNDLE",at)
        if not 0<=(at-decision).total_seconds()<=5:return base("STALE_OR_FUTURE_DECISION",at)
        stream=read(self.root,decision,asof_cutoff=True)
        recent=[r for r in stream.get("quotes",[]) if r.get("status")=="RECENT_REPORTED_OPRA_UNVERIFIED"]
        sig=hashlib.sha256(json.dumps([bundle,sorted(r.get("fingerprint","") for r in recent)],sort_keys=True,allow_nan=False).encode()).hexdigest()
        if sig==self.last_signature and self.last_result is not None:
            return dict(self.last_result,display_status="PRIOR_RESEARCH_NOT_CURRENT_ALERT")
        result=run(bundle,stream,at)
        if result["matched"]:
            self.last_signature=sig;self.last_result=result
            from pathlib import Path
            folder=Path(self.root)/"ameiva_reconciled_research";folder.mkdir(parents=True,exist_ok=True)
            raw=json.dumps(result,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
            try:
                with (folder/(hashlib.sha256(raw).hexdigest()+".json")).open("xb") as f:f.write(raw)
            except FileExistsError:pass
        return result
