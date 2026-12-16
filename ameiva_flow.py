"""Ameiva independent options microstructure; normalized snapshots, no institutional identity inference."""
import json,math
from datetime import datetime,timezone,timedelta
from pathlib import Path
def stamp(x):
    t=datetime.fromisoformat(str(x).replace("Z","+00:00"))
    if t.utcoffset() is None:raise ValueError("aware timestamp required")
    return t.astimezone(timezone.utc)
def num(x):
    if isinstance(x,bool) or not isinstance(x,(int,float)) or not math.isfinite(x):raise ValueError("invalid numeric observation")
    return float(x)
def analyze(envelope,at):
    at=stamp(at)
    if envelope.get("schema")!="AMEIVA_FLOW_R1":raise ValueError("unsupported schema")
    received=stamp(envelope["received_at"]);start=stamp(envelope["window_start"])
    if not start<=received<=at or (at-received).total_seconds()>60 or (received-start).total_seconds()>900:raise ValueError("stale or invalid observation window")
    if not isinstance(envelope.get("source"),str) or not envelope["source"].strip():raise ValueError("source required")
    trades=envelope["trades"]
    if not isinstance(trades,list) or len(trades)>20000:raise ValueError("invalid trade batch")
    groups={};seen=set();duplicates=0;invalid=0
    for t in trades:
        try:
            identity=t["id"]
            if not isinstance(identity,str) or not identity:raise ValueError("trade identity missing")
            if identity in seen:duplicates+=1;continue
            seen.add(identity)
            if t.get("condition")!="REGULAR_SINGLE_LEG" or t.get("multiplier")!=100:raise ValueError("unsupported condition or deliverable")
            tick=stamp(t["trade_at"]);quote=stamp(t["quote_at"]);capture=stamp(t["captured_at"])
            if not start<=tick<=capture<=received or not quote<=tick or (tick-quote).total_seconds()>2 or (capture-tick).total_seconds()>5:raise ValueError("timestamp mismatch")
            bid,ask,price,qty,spot,delta=map(num,(t["bid"],t["ask"],t["price"],t["quantity"],t["spot"],t["delta"]))
            if not 0<bid<ask or not bid<=price<=ask or qty<=0 or qty!=int(qty) or spot<=0:raise ValueError("invalid market values")
            side=t["side"];symbol=t["symbol"]
            if side not in ("C","P") or not isinstance(symbol,str) or not symbol:raise ValueError("invalid contract")
            if not ((side=="C" and 0<=delta<=1) or (side=="P" and -1<=delta<=0)):raise ValueError("delta inconsistent")
            # Signed delta is a supplied estimate. Require causal and recent input.
            d_at=stamp(t["delta_at"]);s_at=stamp(t["spot_at"])
            if not (0<=(tick-d_at).total_seconds()<=60 and 0<=(tick-s_at).total_seconds()<=5):raise ValueError("stale risk inputs")
            g=groups.setdefault(symbol,{"symbol":symbol,"observed":0,"classified":0,"unknown":0,"premium_dollars":0.0,"estimated_signed_delta_notional":0.0,"unclassified_premium_dollars":0.0})
            g["observed"]+=1;g["premium_dollars"]+=price*qty*100
            # Only exact bid or ask prints. Inside-spread trades remain unknown.
            direction=1 if price==ask else -1 if price==bid else 0
            if direction:
                g["classified"]+=1;g["estimated_signed_delta_notional"]+=direction*qty*100*spot*delta
            else:g["unknown"]+=1;g["unclassified_premium_dollars"]+=price*qty*100
        except (KeyError,TypeError,ValueError,OverflowError):invalid+=1
    return {"status":"PARTIAL_UNVERIFIED_FLOW_RESEARCH","source":envelope["source"],"window_start":start.isoformat(),"received_at":received.isoformat(),"rows":sorted(groups.values(),key=lambda r:r["symbol"]),"invalid":invalid,"duplicates":duplicates,"coverage_verified":False,"institutional_identity_verified":False,"opening_closing_verified":False,"dealer_position_verified":False,"decision":"PASS","limitations":["Quote-side classification is estimated, not confirmed aggressor.","No complete feed or independently authenticated data assumed.","Not a signal of institutional identity or net dealer positioning."]}
def read(root,at):
    try:
        path=Path(root)/"ameiva_flow_snapshot.json"
        if path.stat().st_size>20_000_000:raise ValueError("snapshot too large")
        return analyze(json.loads(path.read_text(encoding="utf-8")),at)
    except (OSError,ValueError,KeyError,TypeError,OverflowError):
        return {"status":"MISSING_STALE_OR_INVALID_FLOW","rows":[],"decision":"PASS","coverage_verified":False}
