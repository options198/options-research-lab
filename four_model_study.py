"""Locked-cohort four-model research study. No broker, no promotion path."""
import hashlib,json
from datetime import timedelta
from statistics import mean
from event_forecast import event, outcome, stamp, number, crps
from empirical_contract import research_rank
from session_clock import EquitySessionClock
from validation_diagnostics import regime,paired_benchmark
from quote_stream_replay import replay_stream

MODELS=("A","B","C","D")
MODES={"A":"unconditional","B":"price_only","C":"catalyst","D":"catalyst"}
def fingerprint(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()

def freeze_plan(training, slots, *, train_cutoff, data_kind, horizon=60):
    """Fixed pre-holdout training set, no online learning or holdout tuning."""
    if data_kind not in ("SYNTHETIC","HISTORICAL_RECONSTRUCTION") or horizon not in (60,390,780):
        raise ValueError("unsupported study plan")
    clock=EquitySessionClock(); cutoff=stamp(train_cutoff)
    training=list(training);slots=list(slots)
    if not slots or not training:raise ValueError("empty study")
    ids=[x["id"] for x in training]; test_ids=[x["id"] for x in slots]
    if len(set(ids))!=len(ids) or len(set(test_ids))!=len(test_ids) or set(ids)&set(test_ids):
        raise ValueError("training/holdout overlap or duplicate")
    train_keys={(r["issuer"],r["fingerprint"]) for r in training}
    test_keys={(r["issuer"],r["fingerprint"]) for r in slots}
    if len(train_keys)!=len(ids) or len(test_keys)!=len(test_ids) or train_keys&test_keys:
        raise ValueError("repeated event across partitions")
    for r in training:
        d,_=event(r)
        obs,available,_,_=outcome(r,horizon,d,clock)
        if not d<obs<=available<cutoff-timedelta(days=1):
            raise ValueError("training label not mature at frozen cutoff")
    for r in slots:
        d,_=event(r)
        if d<cutoff or r.get("horizon_basis")!=clock.basis:
            raise ValueError("holdout chronology or basis")
    # No query outcomes in plan digest: outcomes are evaluated separately.
    query=lambda r:{k:v for k,v in r.items() if k!="outcomes"}
    return dict(version="FOUR_MODEL_R1",data_kind=data_kind,horizon=horizon,
        train_cutoff=train_cutoff,training_digest=fingerprint(training),
        slots={r["id"]:fingerprint(query(r)) for r in slots},
        models=list(MODELS),fee=.65,slip=.02,stress_slip=.10,
        live_authorized=False,promotion_authorized=False)

def known_regime(r):
    t=stamp(r["decision_at"]);f=r["regime_features"]
    if not f.get("source_id") or not f.get("fingerprint") or not stamp(f["asof"])<=stamp(f["available_at"])<=t:
        raise ValueError("regime provenance or timing")
    if f.get("verified") is not True or f.get("rights_cleared") is not True:
        raise ValueError("regime verification")
    return regime(return20=f["return20"],realized_vol=f["realized_vol"],prior_vol_median=f["prior_vol_median"])

def predict_slot(plan, training, query, market, contracts, *, surface=None,surface_pairs=None):
    """A/B/C share pricing and execution. D adds regime filter and advanced pricing.
    Query labels are deliberately excluded from the prediction path.
    """
    training=list(training); contracts=list(contracts)
    q={k:v for k,v in query.items() if k!="outcomes"}
    if plan.get("version")!="FOUR_MODEL_R1" or fingerprint(training)!=plan["training_digest"] or plan["slots"].get(q["id"])!=fingerprint(q):
        raise ValueError("frozen plan mismatch")
    clock=EquitySessionClock();h=plan["horizon"];at=stamp(q["decision_at"])
    if at<stamp(plan["train_cutoff"]):raise ValueError("holdout chronology")
    result={}
    for model in MODELS:
        pool=training; kwargs={}
        if model=="D":
            try:
                if surface is None or surface_pairs is None:raise ValueError("surface inputs missing")
                key=known_regime(q)
                pool=[r for r in training if known_regime(r)==key]
                kwargs=dict(pricing="american",surface=surface,surface_pairs=surface_pairs)
            except (ValueError,KeyError,TypeError,AttributeError):
                result[model]=dict(selection="PASS",forecast=None,reason="advanced_inputs_unavailable")
                continue
        report=research_rank(pool,q,market,contracts,h,clock=clock,mode=MODES[model],
                    fee=plan["fee"],slip=plan["slip"],stress_slip=plan["stress_slip"],**kwargs)
        f=report["forecast"]
        ids=report["research_candidates"]
        chosen=next((x for x in report["ranked"] if x["id"] in ids),None)
        record=dict(selection="RESEARCH_CANDIDATE" if chosen else "PASS",
                    forecast=f,reason="eligible" if chosen else "no_eligible_contract")
        if chosen:
            contract=next(c for c in contracts if c["id"]==chosen["id"])
            record.update(contract_id=contract["id"],expires_at=contract["expires_at"],
                          joint_stress_ev=chosen["joint_stress_ev"])
        result[model]=record
    body=dict(plan_digest=fingerprint(plan),event_id=q["id"],symbol=q["issuer"],
              decision_at=q["decision_at"],target_at=clock.end(at,h).isoformat(),
              market_digest=fingerprint(market),chain_digest=fingerprint(contracts),
              horizon=h,models=result,live_authorized=False)
    return dict(body,decision_digest=fingerprint(body))

def score_slot(plan, decision, label, streams, *, observed_by):
    """Separate scoring phase. Historical replay timestamps are reconstructed, not live journals."""
    body={k:v for k,v in decision.items() if k!="decision_digest"}
    if fingerprint(body)!=decision["decision_digest"] or decision["plan_digest"]!=fingerprint(plan) or decision["event_id"] not in plan["slots"]:
        raise ValueError("decision commitment mismatch")
    clock=EquitySessionClock();at=stamp(decision["decision_at"]);cutoff=stamp(observed_by)
    target=clock.end(at,plan["horizon"])
    if target!=stamp(decision["target_at"]) or cutoff<target:raise ValueError("unmatured slot")
    y=None
    if label is not None:
        if label.get("id")!=decision["event_id"] or label.get("issuer")!=decision["symbol"] or stamp(label["decision_at"])!=at:
            raise ValueError("label identity")
        if fingerprint({k:v for k,v in label.items() if k!="outcomes"})!=plan["slots"][decision["event_id"]]:raise ValueError("label/query mismatch")
        _,a,r,_=outcome(label,plan["horizon"],at,clock)
        if a<=cutoff and (plan["data_kind"]=="SYNTHETIC" or label.get("rights_cleared") is True):y=r
    scores={}
    for m in MODELS:
        x=decision["models"][m];f=x["forecast"]; metrics=None
        if y is not None and f and f["status"]=="RESEARCH_DISTRIBUTION":
            metrics=dict(mae=abs(f["mean_log_return"]-y),brier=(f["up_weight"]-float(y>0))**2,
                         crps=crps([p["log_return"] for p in f["paths"]],y),
                         coverage=float(f["log_return_quantiles"]["0.1"]<=y<=f["log_return_quantiles"]["0.9"]))
        if x["selection"]=="PASS": pnl=0.;status="PASS"
        else:
            slot=dict(id=decision["event_id"],selection=x["selection"],contract_id=x["contract_id"],
                      symbol=decision["symbol"],decision_at=decision["decision_at"],
                      recorded_at=decision["decision_at"],expires_at=x["expires_at"],
                      horizon_minutes=plan["horizon"],horizon_basis=clock.basis)
            stream=streams.get(x["contract_id"])
            if stream is None:pnl=None;status="UNRESOLVED_ENTRY"
            else:
                r=replay_stream(slot,stream["quotes"],stream["manifest"],observed_by=observed_by,
                              clock=clock,fee=plan["fee"],slip=plan["slip"])
                pnl=r.get("pnl");status=r["status"]
        scores[m]=dict(metrics=metrics,pnl=pnl,status=status)
    return dict(id=decision["event_id"],cluster=at.date().isoformat(),scores=scores,
                plan_digest=fingerprint(plan),data_kind=plan["data_kind"],live_authorized=False)

def summarize_study(plan, scores):
    scores=list(scores); ids=list(plan["slots"])
    if len(scores)!=len(ids) or set(ids)!={r["id"] for r in scores} or any(r["plan_digest"]!=fingerprint(plan) for r in scores):
        raise ValueError("complete frozen cohort required")
    common=[r for r in scores if all(r["scores"][m]["metrics"] is not None for m in MODELS)]
    # Also isolate A/B/C prediction comparison if D abstains.
    abc=[r for r in scores if all(r["scores"][m]["metrics"] is not None for m in ("A","B","C"))]
    def metrics(rows,models):
        return {m:{k:mean(r["scores"][m]["metrics"][k] for r in rows) for k in ("mae","brier","crps","coverage")} for m in models} if rows else {}
    pnl={}
    for m in MODELS:
        vals=[r["scores"][m]["pnl"] for r in scores]
        pnl[m]=dict(total=sum(vals) if all(v is not None for v in vals) else None,
                    unresolved=sum(v is None for v in vals),passes=sum(r["scores"][m]["status"]=="PASS" for r in scores))
    comparisons={}
    for candidate,baseline in (("B","A"),("C","B"),("D","C")):
        comparisons[candidate+"-"+baseline]=paired_benchmark(
            [dict(id=r["id"],cluster=r["cluster"],candidate=r["scores"][candidate]["pnl"],baseline=r["scores"][baseline]["pnl"]) for r in scores],
            expected_ids=ids)
    return dict(data_kind=plan["data_kind"],opportunities=len(ids),common_all=len(common),common_abc=len(abc),
                forecast_metrics=metrics(common,MODELS),abc_metrics=metrics(abc,("A","B","C")),
                forecast_counts={m:sum(r["scores"][m]["metrics"] is not None for r in scores) for m in MODELS},
                evidence_status="UNVALIDATED_RESEARCH",
                pnl=pnl,paired=comparisons,promotion_authorized=False,live_authorized=False)
