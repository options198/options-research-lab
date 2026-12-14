"""Point-in-time comparison of like-for-like financial facts.
Issuer guidance is not analyst consensus. No invented consensus vintages.
"""
from event_forecast import stamp, number

IDENTITY=("issuer","period","metric","accounting_basis","unit","share_basis")

def compare(actual, expectation, *, event_at, decision_at, min_abs_estimate=.05):
    event,decision=stamp(event_at),stamp(decision_at)
    if event>decision:raise ValueError("event after decision")
    if any(not isinstance(actual.get(k),str) or not actual[k] or actual[k]!=expectation.get(k) for k in IDENTITY):
        raise ValueError("financial metric identity mismatch")
    if actual.get("kind")!="actual" or expectation.get("kind") not in ("analyst_consensus","issuer_guidance_midpoint"):
        raise ValueError("unsupported comparison")
    for r in (actual,expectation):
        if r.get("verified") is not True or r.get("rights_cleared") is not True or not r.get("source_id") or not r.get("fingerprint"):
            raise ValueError("unverified financial vintage")
        if not stamp(r["asof"])<=stamp(r["available_at"])<=decision:
            raise ValueError("future or invalid financial vintage")
    if stamp(expectation["available_at"])>=event or stamp(actual["available_at"])<event or stamp(actual["asof"])<event:
        raise ValueError("expectation not frozen before release or actual before event")
    a=number(actual["value"]); e=number(expectation["value"])
    floor=number(min_abs_estimate)
    if floor<=0:raise ValueError("invalid denominator floor")
    pct=(a-e)/abs(e) if abs(e)>=floor else None
    return dict(metric=actual["metric"],expectation_kind=expectation["kind"],
                absolute_surprise=a-e,relative_surprise=pct,
                eps_consensus_feature_eligible=actual["metric"]=="diluted_eps" and expectation["kind"]=="analyst_consensus" and pct is not None,
                live_authorized=False)
