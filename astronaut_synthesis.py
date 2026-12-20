"""Shared observations, never independent trader votes."""
from noesis_chart_intelligence import analyze
from ameiva_integrity import stamp
from astronaut_horizons import describe
from astronaut_rotation import rotation


def pattern(bars, at):
    chart = analyze(bars, at)
    if not chart.get("signal_eligible") or len(bars) < 5 or chart["age_seconds"] >= 300:
        return {"state":"WAIT_COMPLETE_BARS"}
    if any(b["volume"] <= 0 for b in bars):
        return {"state":"WAIT_VOLUME"}
    hi, lo = chart["opening_high"], chart["opening_low"]
    last, prev = bars[-1], bars[-2]
    sides = []
    volume = value = 0
    for b in bars:
        volume += b["volume"]
        value += sum(b[k] for k in ("high","low","close")) * b["volume"] / 3
        sides.append(1 if b["close"] > value/volume else -1 if b["close"] < value/volume else 0)
    signs = [s for s in sides if s]
    flips = sum(a != b for a,b in zip(signs,signs[1:]))
    c = last["close"]
    if last["low"] < lo and last["high"] > hi:
        state = "BOTH_EDGES_SEQUENCE_UNKNOWN"
    elif last["low"] < lo < c and prev["close"] >= lo:
        state = "LOW_SWEEP_RECLAIM"
    elif last["high"] > hi > c and prev["close"] <= hi:
        state = "HIGH_SWEEP_REJECTION"
    elif min(c,prev["close"]) > hi:
        state = "TWO_CLOSES_ABOVE"
    elif max(c,prev["close"]) < lo:
        state = "TWO_CLOSES_BELOW"
    else:
        state = "UNCONFIRMED"
    return dict(state=state,end=chart["last_completed_at"],vwap_crossings=flips,
                above_estimated_vwap=sides[-1], opening_high=hi,opening_low=lo,
                price=c, relative_volume=chart["recent_volume_ratio"])


def synthesis(state, symbols):
    at = state.get("asof")
    history = state.get("historical_context") or {}
    groups = rotation(state.get("market") or {}, at)
    levels = describe(history,at,symbols)
    result = {}
    for sym in symbols:
        try:
            bars = state["tape"]["charts"][sym]["bars"]
            p = pattern(bars,at)
        except (KeyError,TypeError,ValueError,ArithmeticError,AttributeError,IndexError):
            p = {"state":"WAIT_CHART"}
        h = next((x for x in levels["rows"] if x["symbol"]==sym),{})
        g = next((x for x in groups["rows"] if x["symbol"]==sym),{})
        peer = "UNAVAILABLE"
        if g and p.get("end") and stamp(p["end"])==stamp(groups["bar_end_at"]):
            peer = g["state"]
        weekly = h.get("weekly_state","UNKNOWN")
        direction = {"LOW_SWEEP_RECLAIM":1,"TWO_CLOSES_ABOVE":1,
                     "HIGH_SWEEP_REJECTION":-1,"TWO_CLOSES_BELOW":-1}.get(p["state"],0)
        conflicts = []
        if direction * {"ABOVE_BOTH":1,"BELOW_BOTH":-1}.get(weekly,0)<0:
            conflicts.append("opposes completed weekly trend")
        if direction*p.get("above_estimated_vwap",0)<0:
            conflicts.append("opposes estimated VWAP")
        if direction>0 and peer in ("LAGGING_QQQ","LIMITED_PEER_SUPPORT"):
            conflicts.append("weak relative or peer support")
        if direction<0 and peer=="BROAD_TURN":
            conflicts.append("peers improving")
        result[sym]=dict(costs=costs(state,sym),chart=p,weekly=weekly,daily=h.get("daily_state","UNKNOWN"),
                         rotation=peer,conflicts=conflicts,decision="PASS",
                         probability=None,expected_value=None,execution_authorized=False)
    return result


def summary(rows):
    lines=["Experimental vendor observations. PASS. Catalyst surprise, dealer positioning, executable options prices and net EV unverified here."]
    for sym,r in rows.items():
        p=r["chart"]
        lines.append(f"{sym} {p['state']} at {p.get('end','unavailable')}, estimated VWAP crossings {p.get('vwap_crossings','unknown')}, weekly {r['weekly']}, daily band {r['daily']}, rotation {r['rotation']}. Reported contract spreads {len(r['costs'])}. Counterevidence: {', '.join(r['conflicts']) or 'undetermined'}.")
    return lines


def costs(state, sym):
    """One premium unit, before fees. Supplied metadata never authenticates fills."""
    from math import isfinite
    book = state.get("contracts") or {}
    if book.get("report_recent") is not True:
        return []
    out = []
    from collections import Counter
    counts = Counter(q.get("contract_id") for q in book.get("rows") or []
                     if isinstance(q,dict) and q.get("ticker")==sym and isinstance(q.get("contract_id"),str))
    for q in book.get("rows") or []:
        try:
            if q.get("ticker") != sym or q["quote_integrity"]["metadata_valid"] is not True:
                continue
            ident = q["contract_id"]
            if not ident or counts[ident] != 1:
                continue
            t = stamp(q["quote_at"])
            if not 0 <= (stamp(state["asof"])-t).total_seconds() <= 5:
                continue
            bid, ask = q["bid"], q["ask"]
            if (isinstance(bid,bool) or isinstance(ask,bool) or
                    not 0 < bid <= ask or not isfinite(ask)):
                continue
            out.append(dict(contract=ident,quote_at=t.isoformat(),bid=bid,ask=ask,
                            spread_loss_pct=100*((ask-bid)/ask),verified=False))
        except (KeyError,AttributeError,TypeError,ValueError,ArithmeticError):
            continue
    return out
