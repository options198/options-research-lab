"""R2 integration: explicit research policy and independent scenario robustness."""
from dataclasses import dataclass, asdict
from math import isfinite
from catalyst_engine import analyze, num
from catalyst_features import revision_features
from trader_evidence import evaluate_claim

@dataclass(frozen=True)
class ResearchPolicy:
    min_positive_weight: float = .55
    max_scenario_loss: float = .65
    max_premium_risk: float = 500.
    min_stress_ev: float = 0.
    weight_transfer: float = .15
    def validate(self):
        num(self.min_positive_weight, .5, 1)
        num(self.max_scenario_loss, 0, 1)
        num(self.max_premium_risk, 1, 1e6)
        num(self.min_stress_ev, 0, 1e6)
        num(self.weight_transfer, 0, 1)

def worst_weighted_pnl(pnl, weights, transfer):
    """Move up to transfer mass from highest to lowest outcomes; exact finite support bound."""
    if not pnl or len(pnl) != len(weights):
        raise ValueError("scenario shape")
    transfer = num(transfer, 0, 1)
    if not all(isfinite(x) for x in pnl) or any(not isfinite(w) or w < 0 or w > 1 for w in weights) or abs(sum(weights)-1)>1e-8:
        raise ValueError("invalid scenario distribution")
    w = list(weights)
    order = sorted(range(len(pnl)), key=lambda i:pnl[i])
    low = order[0]
    for i in reversed(order[1:]):
        moved = min(w[i], transfer, 1-w[low])
        w[i] -= moved
        w[low] += moved
        transfer -= moved
        if transfer <= 0: break
    return sum(x*y for x,y in zip(w,pnl))

def research_run(event, market, scenarios, contracts, *, policy=ResearchPolicy(), claim=None):
    """Integrate provenance, valuation features, ranking and robustness; no order path."""
    policy.validate()
    scenarios = list(scenarios)
    names = [s["name"] for s in scenarios]
    if any(not isinstance(n,str) or not n.strip() for n in names) or len(set(names)) != len(names):
        raise ValueError("unique named scenarios required")
    report = analyze(event,market,scenarios,contracts)
    report["policy"] = asdict(policy)
    report["policy_status"] = "PROVISIONAL_NOT_CALIBRATED"
    report["claim_evidence"] = evaluate_claim(claim) if claim is not None else None
    report["valuation_features"] = [
        dict(name=s["name"], **revision_features(old_eps=event["old_eps"],new_eps=s["forward_eps"],multiple=s["multiple"],spot_before=event["spot_before"],spot_now=market["spot"]))
        for s in scenarios]
    weights = [s["weight"] for s in scenarios]
    for r in report["ranked"]:
        pnl = [p["pnl"] for p in r["scenario_pnl"]]
        r["robust_ev"] = worst_weighted_pnl(pnl,weights,policy.weight_transfer)
        reasons=[]
        if r["entry_cost"] > policy.max_premium_risk: reasons.append("premium_budget")
        if r["scenario_positive_weight"] < policy.min_positive_weight: reasons.append("scenario_weight")
        if r["worst_scenario_return"] < -policy.max_scenario_loss: reasons.append("scenario_downside")
        if r["stress_ev"] <= policy.min_stress_ev: reasons.append("execution_stress")
        if r["robust_ev"] <= 0: reasons.append("weight_stress")
        if not r["research_filter"]: reasons.append("r1_filter")
        if claim is not None and not report["claim_evidence"]["replay_eligible"]: reasons.append("unverified_claim")
        r["r2_rejection_reasons"]=reasons
        r["full_premium_at_risk"]=r["entry_cost"]
    report["research_candidates"]=[r["id"] for r in report["ranked"] if not r["r2_rejection_reasons"]]
    report["decision"]="PASS"
    report["live_authorized"]=False
    return report
