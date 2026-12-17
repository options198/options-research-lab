"""Failure review from frozen forecasts, not automatic retraining.
Errors are observed discrepancies, not proven causal explanations.
"""
from collections import Counter
from event_forecast import stamp, number
from ameiva_calibration_r4 import row_times, identity, probability

def review(rows, *, expected_ids, observed_by):
    rows=list(rows);ids=list(expected_ids)
    if len(ids)!=len(set(ids)) or len(rows)!=len(ids) or {r["id"] for r in rows}!=set(ids):
        raise ValueError("frozen cohort mismatch")
    cutoff=stamp(observed_by);counts=Counter();cases=[]
    for r in rows:
        d,f,t=row_times(r);identity(r);p=probability(r["p"])
        lo,mid,hi=map(number,(r["q10"],r["q50"],r["q90"]))
        if not lo<=mid<=hi or f>cutoff:raise ValueError("invalid forecast or cutoff")
        tags=[];o=r.get("outcome")
        if t>cutoff:tags=["PENDING"]
        elif o is None or stamp(o["available_at"])>cutoff:tags=["MISSING_OUTCOME"]
        else:
            from ameiva_calibration_r4 import label
            y,_=label(r)
            actual=number(o["log_return"])
            if (actual>0)!=bool(y):raise ValueError("inconsistent outcome")
            if p!=.5 and (p>.5)!=bool(y):tags.append("DIRECTION_MISS")
            if actual<lo:tags.append("BELOW_PREDICTED_INTERVAL")
            if actual>hi:tags.append("ABOVE_PREDICTED_INTERVAL")
            if "predicted_iv_change" in r and "iv_change" in o:
                v=number(r["predicted_iv_change"]);a=number(o["iv_change"])
                if v*a<0:tags.append("IV_DIRECTION_MISS")
            if not tags:tags=["NO_FLAG_IN_REVIEW"]
        counts.update(tags)
        cases.append(dict(id=r["id"],tags=tags,review_status="RESEARCH_ONLY"))
    return dict(scheduled=len(ids),counts=dict(counts),cases=cases,
                decision="PASS",automatic_retraining_authorized=False,
                limitation="Flags are forecast discrepancies, not evidence of why a trade lost. No execution P&L inferred.")
