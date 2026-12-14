"""Revision-aware issuer guidance comparison, date-only revisions kept separate."""
from event_forecast import stamp,number
from datetime import date
def latest_guidance(actual, revisions):
    """Date-only records cannot be used on the release's same day."""
    d=stamp(actual["accepted_at"]).date()
    candidates=[]
    for r in revisions:
        if r["issuer"]!=actual["issuer"] or r["period"]!=actual["period"]:continue
        if r.get("kind")!="issuer_guidance_midpoint" or not r.get("source_url"):raise ValueError("guidance provenance")
        rd=date.fromisoformat(r["release_date"])
        if rd>=d:continue
        number(r["adjusted_eps"]);number(r["revenue_millions"])
        candidates.append((rd,r))
    if not candidates:return None
    candidates.sort(key=lambda x:x[0])
    if len(candidates)>1 and candidates[-1][0]==candidates[-2][0]:raise ValueError("ambiguous guidance revision")
    r=candidates[-1][1]
    return dict(period=actual["period"],reference_date=r["release_date"],reference_eps=r["adjusted_eps"],
                actual_eps=actual["adjusted_eps"],difference=actual["adjusted_eps"]-r["adjusted_eps"],
                reference_kind="latest_located_issuer_guidance",market_training_eligible=False,
                completeness_verified=False)
