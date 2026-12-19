"""R3 independent benchmark and exit-policy experiments; not proprietary trader replication."""
from datetime import timedelta
from event_forecast import stamp,number
from ameiva_alpha_r3 import positive,structure

def rsi_wilder(closes,period=14):
    if type(period) is not int or period<2 or len(closes)<=period:return None
    prices=list(map(positive,closes))
    changes=[b-a for a,b in zip(prices,prices[1:])]
    gain=sum(max(0,x) for x in changes[:period])/period
    loss=sum(max(0,-x) for x in changes[:period])/period
    for x in changes[period:]:
        gain=((period-1)*gain+max(0,x))/period
        loss=((period-1)*loss+max(0,-x))/period
    return 50. if gain==loss==0 else 100. if loss==0 else 100-100/(1+gain/loss)

def reversal_baseline(bars,decision_at):
    """Independent partial SPY benchmark: RSI extremes + sweep.
    Does NOT implement Shen's complete score, trend filters or licensed indicator.
    Requires an actual regular-session contiguous prefix; no trade authorization.
    """
    from ameiva_integrity import session_bounds,session_class,ET
    at=stamp(decision_at)
    if session_class(at)!="REGULAR":return dict(status="OUTSIDE_SESSION",side=None,decision="PASS")
    opened,closed=session_bounds(at.astimezone(ET).date())
    if at<opened+timedelta(minutes=5) or at>=min(closed-timedelta(minutes=5),opened+timedelta(minutes=350)):
        return dict(status="TIME_FILTER",side=None,decision="PASS")
    if len(bars)<15:return dict(status="INSUFFICIENT_BARS",side=None,decision="PASS")
    prev=opened
    for b in bars:
        start,end,avail=map(stamp,(b["start_at"],b["end_at"],b["available_at"]))
        if start!=prev or end-start!=timedelta(minutes=1) or not end<=avail<=at or end>closed:
            raise ValueError("incomplete or future minute bar")
        prev=end
    if at-prev>timedelta(minutes=1):return dict(status="STALE",side=None,decision="PASS")
    rsi=rsi_wilder([b["close"] for b in bars])
    pattern=structure(bars,decision_at)["pattern"]
    side="C" if rsi<=21 and pattern=="LOW_SWEEP_RECLAIM" else "P" if rsi>=77 and pattern=="HIGH_SWEEP_REJECT" else None
    return dict(status="PARTIAL_BENCHMARK",side=side,rsi=rsi,pattern=pattern,
                decision="PASS",probability=None,execution_authorized=False)

def exit_policy(slot, quotes, manifest, *, observed_by, clock, profit=.20, stop=.125, fee=.65, slip=.02):
    """One-contract long option, first eligible observed bid after entry.
    Compare policies on identical frozen entries, with complete declared path.
    Threshold crossing is evaluated on NET liquidation return; never midpoint.
    Unresolved quotes block aggregate P&L. No actual fill inferred.
    """
    from quote_stream_replay import replay_stream
    quotes=list(quotes)
    fixed=replay_stream(slot,quotes,manifest,observed_by=observed_by,clock=clock,fee=fee,slip=slip)
    if fixed["status"]!="QUOTE_PROXY":return dict(fixed,policy="BRACKET_R3")
    p=positive(profit);s=positive(stop)
    if s>=1:raise ValueError("stop must be below 100%")
    entry=stamp(fixed["entry_at"]);end=stamp(fixed["exit_at"])
    entry_quote=next(q for q in quotes if stamp(q["quote_at"])==entry)
    entry_available=stamp(entry_quote["available_at"])
    debit=fixed["entry_cost"]
    # Reject the path if any intermediate observed quote is malformed/unverified.
    # Earliest usable liquidation is a quote proxy, not evidence of available size at order arrival.
    path=sorted((q for q in quotes if entry<stamp(q["quote_at"])<=end),key=lambda q:stamp(q["quote_at"]))
    for q in path:
        t=stamp(q["quote_at"]);a=stamp(q["available_at"])
        if not (q.get("verified") is True and q.get("rights_cleared") is True and q.get("source_id") and q.get("fingerprint")
                and q.get("multiplier")==100 and q.get("standard_deliverable") is True and clock.is_open(t)
                and t<=a<=stamp(observed_by) and (a-t).total_seconds()<=2):
            return dict(slot_id=slot["id"],status="UNRESOLVED_EXIT",reason="invalid_intermediate_path",live_authorized=False)
        b,ask=number(q["bid"]),number(q["ask"])
        if not 0<b<=ask or number(q["bid_size"])<1 or number(q["ask_size"])<1:
            return dict(slot_id=slot["id"],status="UNRESOLVED_EXIT",reason="invalid_intermediate_quote",live_authorized=False)
    # Model detection and execution separately: the next observed quote after
    # trigger availability is the exit proxy, not the trigger quote itself.
    trigger=None
    usable=[q for q in path if stamp(q["available_at"])<=end and stamp(q["quote_at"])>entry_available]
    if len({stamp(q["available_at"]) for q in usable})!=len(usable):
        return dict(slot_id=slot["id"],status="UNRESOLVED_EXIT",reason="ambiguous_receipt_order",live_authorized=False)
    for q in sorted(usable,key=lambda q:stamp(q["available_at"])):
        t,a=stamp(q["quote_at"]),stamp(q["available_at"])
        if a>end or t<=entry_available:continue
        if trigger and t>trigger[0] and a<=end:
            pnl=100*max(0,number(q["bid"])-slip)-fee-debit
            return dict(fixed,policy="BRACKET_R3",exit_at=t.isoformat(),pnl=pnl,net_return=pnl/debit,trigger=trigger[1])
        if trigger is None:
            pnl=100*max(0,number(q["bid"])-slip)-fee-debit
            r=pnl/debit
            if r>=p or r<=-s:trigger=(a,"TAKE_PROFIT" if r>=p else "STOP")
    if trigger:
        return dict(slot_id=slot["id"],status="UNRESOLVED_EXIT",reason="no_post_trigger_quote",live_authorized=False)
    return dict(fixed,policy="BRACKET_R3",trigger="TIME_EXIT")
