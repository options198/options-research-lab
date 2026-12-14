"""Deterministic quote-stream replay. Completeness is a provider assertion, not proven here."""
from datetime import timedelta
from event_forecast import stamp,number
from quote_replay import replay

def replay_stream(slot, quotes, manifest, *, observed_by, clock, fee=.65, slip=.02, max_wait_seconds=30):
    out=dict(slot_id=slot["id"],live_authorized=False,actual_fill_verified=False)
    if slot.get("selection")=="PASS":return dict(out,status="PASS",pnl=0.)
    if slot.get("selection")!="RESEARCH_CANDIDATE":raise ValueError("selection")
    wait=number(max_wait_seconds)
    if not 0<=wait<=300:raise ValueError("quote window")
    at=stamp(slot["decision_at"]); frozen=stamp(slot["recorded_at"]); cutoff=stamp(observed_by)
    end=clock.end(at,slot["horizon_minutes"]); expiry=stamp(slot["expires_at"])
    if not at<=frozen<=cutoff or end>=expiry or slot.get("horizon_basis")!=clock.basis:raise ValueError("slot chronology")
    if not clock.is_open(end):
        return dict(out,status="UNRESOLVED_EXIT",reason="close_endpoint_requires_predeclared_exit_rule")
    if (manifest.get("contract_id")!=slot["contract_id"] or manifest.get("symbol")!=slot["symbol"]
        or manifest.get("complete") is not True or manifest.get("rights_cleared") is not True
        or not manifest.get("source_id") or not manifest.get("fingerprint")
        or stamp(manifest["start_at"])>at or stamp(manifest["end_at"])<end+timedelta(seconds=wait)
        or stamp(manifest["end_at"])>cutoff):
        return dict(out,status="UNRESOLVED_ENTRY",reason="unverified_stream_coverage")
    rows=list(quotes); keys=set(); parsed=[]
    for q in rows:
        if q.get("contract_id")!=slot["contract_id"] or q.get("symbol")!=slot["symbol"]:raise ValueError("stream identity")
        t=stamp(q["quote_at"]); a=stamp(q["available_at"])
        if not stamp(manifest["start_at"])<=t<=stamp(manifest["end_at"]) or not t<=a<=cutoff:raise ValueError("stream chronology")
        if t in keys:raise ValueError("ambiguous equal-time quotes; sequence adapter required")
        keys.add(t)
        parsed.append((t,a,q))
    def first(anchor,entry):
        candidates=[(t,a,q) for t,a,q in parsed if anchor<=t<=anchor+timedelta(seconds=wait) and (not entry or t>frozen)]
        if not candidates:return None
        # First observation, not first favorable or first valid observation.
        t,a,q=min(candidates,key=lambda x:x[0])
        if a>anchor+timedelta(seconds=wait):return None
        return q
    return replay(slot,first(at,True),first(end,False),observed_by=observed_by,clock=clock,fee=fee,slip=slip,max_wait_seconds=wait)
