"""Frozen one-contract research policies and a lagged challenger. No order tools."""
from collections import defaultdict
from datetime import timedelta
import hashlib
import json
from pathlib import Path
import sqlite3
from statistics import mean

from ameiva_integrity import option_quote_integrity, session_class, stamp
from ameiva_lab import missing_evidence
from ameiva_validation import _ledger_quotes, raw, number
from noesis_chart_intelligence import analyze
from session_clock import EquitySessionClock

VERSION = "ameiva_policies_v1"
RULES = {
    "cash":"No trade, zero dollars per observation",
    "near":"Nearest eligible strike in the price reaction direction",
    "trend":"Reaction and relative strength agree",
    "fade":"Opposite the initial reaction",
    "surprise":"Earnings surprise and guidance point the same way",
    "divergence":"Guidance opposes the initial reaction",
    "breakout":"Completed opening range break with VWAP, relative strength and momentum",
    "participation":"Breakout with above-average recent volume",
    "robust":"Highest return after execution and probability stress, positive only",
    "adaptive":"Past-only comparison, defaults to cash during warmup",
}


def chart_at(bundle):
    feed = bundle.get("chart_snapshot")
    if not feed:
        return {}
    q = bundle["query"]
    when = stamp(q["decision_at"])
    if (feed["symbol"] != q["issuer"] or not feed.get("source_id") or
            not feed.get("fingerprint") or feed.get("rights_cleared") is not True or
            not feed.get("bars") or len(feed["bars"]) > 78 or
            not stamp(feed["bars"][-1]["end_at"]) <= stamp(feed["captured_at"]) <= when):
        raise ValueError("chart identity, rights or timing")
    chart = analyze(feed["bars"], when)
    if not chart["signal_eligible"]:
        raise ValueError("no eligible completed chart")
    return chart


def choices(packet, bundle, horizon):
    """Keep comparison policies independent of whether the EV policy picked anything."""
    q = bundle["query"]
    feats = {k:number(v["value"]) for k,v in q["features"].items()}
    chart = chart_at(bundle)
    view = packet["horizons"][horizon]
    spot = number(bundle["market"]["spot"])
    cards = [c for c in view["contracts"] if c["quote_metadata_valid"]
             and c["full_premium_and_fees_at_risk"] + 8 <= 500
             and c["quote"]["underlying"] == q["issuer"]]
    def nearest(value):
        side = "C" if value>0 else "P" if value<0 else None
        return min((c for c in cards if c["side"] == side),
                   key=lambda c:(abs(c["strike"]-spot),c["quote"]["spread_cost_dollars"],c["contract_id"]),
                   default=None)

    move, rs = feats["reaction"], feats["relative_strength"]
    guide, eps = feats["guidance_revision"], feats["eps_surprise"]
    sign = {"ABOVE_RANGE_AND_VWAP":1, "BELOW_RANGE_AND_VWAP":-1}.get(chart.get("structure"),0)
    confirm = sign and all(sign*x > 0 for x in (rs, chart.get("momentum_5m_pct") or 0,
                                                  chart.get("momentum_15m_pct") or 0))
    breakout = nearest(sign) if confirm else None
    best = next((c for c in cards if c["passes_provisional_model_filters"]),None)
    selected = dict(cash=None, near=nearest(move), fade=nearest(-move),
                    trend=nearest(move) if move*rs>0 else None,
                    surprise=nearest(guide) if eps*guide>0 else None,
                    divergence=nearest(guide) if guide*move<0 else None,
                    breakout=breakout, participation=breakout if (chart.get("recent_volume_ratio") or 0)>1 else None,
                    robust=best)
    return {k:({"id":v["contract_id"],"ask":v["quote"]["ask"],"quote":v["quote"]}
               if v else None) for k,v in selected.items()}


def connect(root):
    db = sqlite3.connect(Path(root)/(VERSION+".sqlite3"),timeout=3)
    db.execute("""CREATE TABLE IF NOT EXISTS journal
      (key TEXT PRIMARY KEY, record BLOB NOT NULL, checksum TEXT NOT NULL)""")
    return db


def records(db):
    groups = {"case":{}, "outcome":{}}
    for key, data, checksum in db.execute("SELECT key,record,checksum FROM journal"):
        if hashlib.sha256(data).hexdigest()!=checksum:
            raise ValueError("policy journal digest mismatch")
        kind, identity = key.split(":",1)
        item = json.loads(data)
        if item["key"] != key:
            raise ValueError("policy journal identity mismatch")
        groups[kind][identity] = item
    return groups["case"], groups["outcome"]


def insert(db, key, value):
    data = raw(dict(value,key=key))
    db.execute("INSERT INTO journal VALUES(?,?,?)",(key,data,hashlib.sha256(data).hexdigest()))


def learn(cases, outcomes, horizon, cutoff):
    """Only use results actually recorded before the next decision, with a 24h gap."""
    past = [(c,outcomes.get(k)) for k,c in cases.items()
            if c["horizon"]==horizon and stamp(c["target"]) < cutoff - timedelta(days=1)]
    if len({c["decision"][:10] for c,_ in past})<20:
        return "cash","WARMUP"
    if any(not o or stamp(o["scored_at"])>=cutoff or o["status"]!="COMPLETE" for c,o in past):
        return "cash","INCOMPLETE_PRIOR_COHORT"
    valid = {}
    for rule in RULES:
        if rule in ("adaptive","cash") or sum(c["choices"][rule] is not None for c,_ in past)<10:
            continue
        if rule in ("breakout", "participation") and any(not c.get("chart_present") for c,_ in past):
            continue
        stressed = [o["stress"][rule] for _,o in past]
        score = (sum(stressed)-max(stressed))/(len(stressed)-1)
        if score > 0:
            valid[rule] = score
    if not valid:
        return "cash","NO_ROBUST_LEADER"
    return max(valid,key=valid.get),"PRIOR_ONLY"


def register(root, packet, bundle, now):
    from noesis_decision_packet import digest
    at = stamp(now)
    start = stamp(packet["decision_at"])
    if (packet.get("data_kind")!="PROSPECTIVE_RESEARCH" or bundle.get("data_kind")!=packet["data_kind"]
        or packet.get("decision")!="PASS" or packet.get("live_authorized") is not False
        or packet.get("input_sha256")!=digest(bundle) or packet["symbol"]!=bundle["query"]["issuer"]
        or stamp(bundle["query"]["decision_at"])!=start or not 0<=(at-start).total_seconds()<=5
        or missing_evidence(packet) or not packet.get("questions")):
        raise ValueError("requires complete, current prospective evidence")
    clock = EquitySessionClock()
    db = connect(root)
    added = 0
    try:
        with db:
            db.execute("BEGIN IMMEDIATE")
            cases, outcomes = records(db)
            for h, view in packet["horizons"].items():
                if not view["target_at"] or not view["contracts"] or view.get("forecast_status")!="RESEARCH_DISTRIBUTION":
                    continue
                if int(h) not in clock.horizons or stamp(view["target_at"]) != clock.end(start,int(h)):
                    raise ValueError("invalid strategy target")
                key = digest([packet["symbol"],start.isoformat(),h])
                if key in cases:
                    if cases[key]["input"] != packet["input_sha256"]:
                        raise ValueError("revised decision blocked")
                    continue
                picks = choices(packet,bundle,h)
                if not any(c["quote_metadata_valid"] for c in view["contracts"]):
                    continue
                if any(v and not option_quote_integrity(v["quote"],at)["metadata_valid"] for v in picks.values()):
                    raise ValueError("stale policy quote")
                rule, why = learn(cases,outcomes,h,start)
                picks["adaptive"] = picks[rule]
                item = dict(symbol=packet["symbol"],decision=start.isoformat(),registered_at=at.isoformat(),
                            horizon=h,target=view["target_at"],choices=picks,adaptive_rule=rule,
                            reason=why,input=packet["input_sha256"],chart_present=bool(bundle.get("chart_snapshot")))
                insert(db,"case:"+key,item)
                added+=1
    finally:
        db.close()
    return added


def mark(case, observations, now):
    target = stamp(case["target"])
    if now < target+timedelta(seconds=10):
        return None
    base, stress, exits = {},{},{}
    for rule, choice in case["choices"].items():
        if not choice:
            base[rule] = stress[rule] = 0.
            continue
        cid = choice["id"]
        quotes = set()
        for q in observations.get(cid, []):
            try:
                qt, captured = stamp(q["quote_at"]), stamp(q["captured_at"])
                bid, ask = number(q["bid"]), number(q["ask"])
                if (q["contract_id"]==cid and q.get("feed")=="opra" and q.get("source_id") and q.get("fingerprint")
                    and session_class(qt,0)=="REGULAR" and 0 <= (qt-target).total_seconds() <= 5
                    and 0 <= (captured-qt).total_seconds() <= 5 and captured<=now and 0<bid<=ask
                    and min(number(q["bid_size"]),number(q["ask_size"]))>=1):
                    quotes.add((qt, bid, ask, q["source_id"]))
            except (KeyError,TypeError,ValueError,OverflowError):
                continue
        if not quotes:
            continue
        first = min(q[0] for q in quotes)
        nearest = [q for q in quotes if q[0]==first]
        if len(nearest)!=1:
            continue
        qt,bid,ask,source = nearest[0]
        exits[cid] = dict(quote_at=qt.isoformat(),bid=bid,ask=ask,source=source)
        def net(slip):
            return round(100*(max(0,bid-slip)-choice["ask"]-slip)-1.30,6)
        base[rule],stress[rule] = net(.02),net(.10)
    return dict(status="COMPLETE" if len(base)==len(RULES) else "UNRESOLVED",
                net=base,stress=stress,exits=exits,scored_at=now.isoformat())


def report(root, now):
    """Only lock complete outcomes. Missing or ambiguous quotes stay visible."""
    root = Path(root)
    now = stamp(now)
    empty = dict(decision="PASS",rules=RULES,registered=0,pending=0,unresolved=0,
                 rows=[],latest=[],actual_fills=False, independent_validation=False)
    if not (root/(VERSION+".sqlite3")).exists():
        return dict(empty,status="AWAITING_PROSPECTIVE_CASES")
    by_id = defaultdict(list)
    src = root/"ameiva_validation_observations.json"
    if src.is_file():
        if src.stat().st_size>20000000:
            raise ValueError("observation file too large")
        values = json.loads(src.read_text(encoding="utf-8-sig"))
        if not isinstance(values,list):
            raise ValueError("invalid observations")
        for item in values:
            if isinstance(item,dict) and isinstance(item.get("contract_id"),str):
                by_id[item["contract_id"]].append(item)
    db = connect(root)
    try:
        cases, outcomes = records(db)
        for key,case in cases.items():
            if key in outcomes or stamp(case["target"])+timedelta(seconds=10)>now:
                continue
            ids = {q["id"] for q in case["choices"].values() if q}
            obs = {cid:by_id[cid]+_ledger_quotes(root,cid,case["target"],("opra",)) for cid in ids}
            result = mark(case,obs,now)
            if result["status"]=="COMPLETE":
                try:
                    with db:
                        insert(db,"outcome:"+key,result)
                except sqlite3.IntegrityError:
                    pass  # concurrent snapshot already resolved this case
        cases, outcomes = records(db)
    finally:
        db.close()
    closed = defaultdict(list)
    for key,c in sorted(cases.items(),key=lambda item:item[1]["decision"],reverse=True):
        if stamp(c["registered_at"])>now:
            continue
        empty["registered"]+=1
        if stamp(c["target"])+timedelta(seconds=10)>now:
            empty["pending"]+=1
        elif key not in outcomes or stamp(outcomes[key]["scored_at"])>now:
            empty["unresolved"]+=1
        else:
            closed[c["horizon"]].append((c,outcomes[key]))
        if len(empty["latest"])<9:
            empty["latest"].append({k:c[k] for k in ("symbol","decision","horizon","adaptive_rule","reason","chart_present")})
    for h,pairs in sorted(closed.items(),key=lambda kv:int(kv[0])):
        for rule in RULES:
            pnl = [o["net"][rule] for c,o in pairs]
            empty["rows"].append(dict(horizon=h,rule=rule,n=len(pnl),
                active=sum(c["choices"][rule] is not None for c,o in pairs),
                mean_net=mean(pnl),mean_stress=mean(o["stress"][rule] for c,o in pairs),
                vs_near=mean(o["net"][rule]-o["net"]["near"] for c,o in pairs),
                without_best=(sum(pnl)-max(pnl))/(len(pnl)-1) if len(pnl)>1 else None))
    return dict(empty,status=("AWAITING_PROSPECTIVE_CASES" if not empty["registered"] else
                              "INCOMPLETE" if empty["unresolved"] else "RESEARCH_ONLY"))
