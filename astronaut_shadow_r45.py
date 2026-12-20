"""Prospective, local-only research. No execution, automatic promotion or feed fallback."""
from collections import Counter
from contextlib import closing
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import math
from pathlib import Path
import sqlite3
import astronaut_benbsp as ben
from statistics import mean

from ameiva_integrity import stamp, session_class, option_quote_integrity
from astronaut_research_cache import folder, SYMBOLS
from astronaut_recovery_r39 import digest
from event_forecast import event
from session_clock import EquitySessionClock

POLICY = "R45_LONG_ONE_1S_5S_V1"
FLAGS = dict(decision="PASS", execution_authorized=False, independently_verified=False,
             profitability_verified=False, actual_fills=False)


def database(root):
    path = folder(root)
    path.mkdir(exist_ok=True, parents=True)
    db = sqlite3.connect(path/"shadow_r45.sqlite", timeout=2)
    db.executescript("""
    CREATE TABLE IF NOT EXISTS memory(
        id TEXT PRIMARY KEY, symbol TEXT, observed TEXT, payload TEXT, fingerprint TEXT);
    CREATE INDEX IF NOT EXISTS memory_by_name ON memory(symbol,observed);
    CREATE TABLE IF NOT EXISTS cases(
        id TEXT PRIMARY KEY, event_id TEXT, contract TEXT, registered TEXT,
        target TEXT, payload TEXT, fingerprint TEXT);
    CREATE TABLE IF NOT EXISTS outcomes(
        id TEXT PRIMARY KEY, observed TEXT, payload TEXT, fingerprint TEXT);
    """)
    return db


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",",":"),allow_nan=False)


def hypothesis(query):
    """A test of earnings reaction, not a reconstruction of trader positions."""
    _, features = event(query)
    if "earning" not in query["kind"].lower():
        return "NOT_EARNINGS"
    surprise = features["eps_surprise"]
    reaction = features["reaction"]
    guidance = features["guidance_revision"]
    if not surprise or not reaction:
        return "NEUTRAL"
    if surprise * reaction < 0:
        return "DIVERGENCE_GUIDANCE_CONFLICT" if surprise * guidance < 0 else "DIVERGENCE"
    return "ALIGNED"


def remember(root, bundle, engines, observed):
    query=bundle["query"]
    decision,_=event(query)
    at=stamp(observed)
    symbol=query["issuer"]
    if (bundle.get("data_kind")!="PROSPECTIVE_RESEARCH" or symbol not in SYMBOLS
            or not 0 <= (at-decision).total_seconds() <= 5):
        raise ValueError("event identity or freshness")
    key=digest([symbol,query["id"],decision.isoformat()])
    curve=engines.get("historical",{}).get("result") or {}
    vol=engines.get("volatility",{}).get("result") or {}
    packet=engines.get("decision_packet",{}).get("result") or {}
    if packet and (packet.get("input_sha256")!=digest(bundle) or packet["symbol"]!=symbol or packet["event_id"]!=query["id"]
                   or stamp(packet["decision_at"])!=decision or packet.get("decision")!="PASS"
                   or packet.get("data_kind")!="PROSPECTIVE_RESEARCH"):
        raise ValueError("packet identity")
    # Expectations must be observable before the announcement, not just by decision time.
    expectation=bundle.get("catalyst",{}).get("expectations") or {}
    accepted=(expectation.get("public") is True and expectation.get("rights_cleared") is True
              and expectation.get("source_id") and expectation.get("fingerprint") and
              stamp(expectation["asof"])<=stamp(expectation["available_at"])<stamp(query["published_at"]))
    reaction=query["features"]["reaction"]["value"]
    context=dict(reaction_sign=(1 if reaction>0 else -1 if reaction<0 else 0) if accepted else None,
                 event_key=key, symbol=symbol, observed=at.isoformat(),
                 decision_at=decision.isoformat(), bundle_hash=digest(bundle),
                 expectation_reaction=hypothesis(query) if accepted else "MISSING_PRE_EVENT_EXPECTATIONS", hypothesis_only=True,
                 engine_status={k:engines.get(k,{}).get("status","MISSING_EVIDENCE")
                                for k in ("historical","volatility","contract_ev","valuation")},
                 horizons=[{k:r.get(k) for k in ("horizon_minutes","status","matched_days",
                             "mean_log_return","log_return_quantiles","iv_change_quantiles")}
                           for r in curve.get("horizons",[]) if r.get("symbol")==symbol
                           and r.get("event_id")==query["id"] and stamp(r["decision_at"])==decision],
                 variance=vol.get("forecasts",{}) if vol.get("symbol")==symbol else {},
                 contract_research={h:[{k:c.get(k) for k in
                        ("contract_id","modeled_net_ev","joint_stress_ev","passes_cross_model_review")}
                        for c in v.get("contracts",[])[:1]]
                        for h,v in packet.get("horizons",{}).items()} if accepted and not packet.get("blockers") else {},
                 valuation_status={h:v["status"] for h,v in packet.get("horizons",{}).items()},
                 **FLAGS)
    structure=ben.event_context(root,symbol,decision)
    if structure:
        context["benbsp"]=structure
    clock=EquitySessionClock()
    with closing(database(root)) as db, db:
        if not db.execute("INSERT OR IGNORE INTO memory VALUES(?,?,?,?,?)",
                          (key,symbol,at.isoformat(),encode(context),digest(context))).rowcount:
            return "DUPLICATE"
        if not accepted or packet.get("blockers"):
            return "MEMORY_ONLY"
        registered=0
        for h,slot in packet.get("horizons",{}).items():
            if h not in ("60","390","780") or slot["status"]!="MODELED_RESEARCH_ONLY":
                continue
            target=stamp(slot["target_at"])
            if target!=clock.end(decision,int(h)) or target<=at:
                raise ValueError("incorrect target")
            # Precommitted first eligible contract in the canonical stress ranking.
            for c in slot["contracts"]:
                if c.get("passes_cross_model_review") is not True:
                    continue
                q=c["quote"]
                if (not option_quote_integrity(q,at)["metadata_valid"] or
                        q["contract_id"]!=c["contract_id"] or q["underlying"]!=symbol or
                        q["multiplier"]!=100 or stamp(q["expiry"])<=target or
                        not stamp(q["quote_at"])<=stamp(q["captured_at"])<=decision):
                    continue
                case=dict(policy=POLICY,event_key=key,contract_id=q["contract_id"],symbol=symbol,
                          registered_at=at.isoformat(),target=target.isoformat(),horizon=h,
                          quote_hash=digest(q),expected_net=c["modeled_net_ev"],
                          fee_per_side=.65,slip_per_share=.02,**FLAGS)
                if structure and structure["direction"]:
                    case["benbsp"]=structure
                    case["structure_agrees"]=(structure["direction"]>0)==(q["side"].upper() in ("C","CALL"))
                    case["early_at"]=clock.end(decision,int(h)//2).isoformat()
                db.execute("INSERT INTO cases VALUES(?,?,?,?,?,?,?)",
                           (digest([POLICY,key,h]),key,q["contract_id"],at.isoformat(),
                            target.isoformat(),encode(case),digest(case)))
                registered+=1
                break
    return "RECORDED" if registered else "MEMORY_ONLY"


def latest(root,at):
    path=folder(root)/"shadow_r45.sqlite"
    if not path.exists():
        return {}
    out={}
    try:
        with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True,timeout=.2)) as db:
            for symbol,payload,fingerprint in db.execute(
                    "SELECT symbol,payload,fingerprint FROM memory WHERE observed BETWEEN ? AND ? ORDER BY observed",
                    ((at-timedelta(minutes=30)).isoformat(),at.isoformat())):
                row=json.loads(payload)
                if digest(row)==fingerprint and row["symbol"]==symbol:
                    out[symbol]=row
    except (sqlite3.Error,ValueError,KeyError):
        return {}
    return out


def first_quote(db,contract,start,asof):
    """Use only quotes actually received after the latency floor within five seconds."""
    if db is None:
        return None
    end=min(asof,start+timedelta(seconds=5))
    sql="""SELECT fingerprint,exchange_at,received,payload FROM events
           WHERE symbol=? AND feed='opra' AND kind='q' AND exchange_at BETWEEN ? AND ?
           ORDER BY received,seq"""
    for fp,ex,received,raw in db.execute(sql,(contract,start.isoformat(),end.isoformat())):
        try:
            row=json.loads(raw)
            t,r=stamp(ex),stamp(received)
            if (sha256(("opra:"+raw).encode()).hexdigest()!=fp or row["T"]!="q" or
                row["S"]!=contract or stamp(row["t"])!=t or not start<=t<=r<=end or
                session_class(t,0)!="REGULAR" or session_class(r,0)!="REGULAR"):
                continue
            health=db.execute("SELECT state FROM health WHERE feed='opra' AND at<=? ORDER BY seq DESC LIMIT 1",
                              (received,)).fetchone()
            if health!=("subscribed",):
                continue
            b,a,bs,az=(row[k] for k in ("bp","ap","bs","as"))
            if not all(type(x) in (int,float) and math.isfinite(x) for x in (a,b,bs,az)):
                continue
            if 0<b<a and min(bs,az)>=1:
                return dict(bid=b,ask=a,received=received,exchange_at=ex,fingerprint=fp)
        except (ValueError,KeyError,TypeError,OverflowError):
            continue
    return None


def score(case,entry,exit_quote):
    result=dict(status="MISSING_ENTRY" if not entry else "MISSING_EXIT",
                entry=entry,exit=exit_quote,**FLAGS)
    if not entry or not exit_quote:
        return result
    gross=100*(exit_quote["bid"]-entry["ask"])
    costs=2*(case["fee_per_side"]+100*case["slip_per_share"])
    net=gross-costs
    return dict(result,status="HYPOTHETICAL",gross=gross,net=net,double_cost_net=gross-2*costs,
                error=net-case["expected_net"],attribution="ADVERSE_QUOTE_MOVE" if gross<0 else
                "COST_DRAG" if net<=0 else "POSITIVE_AFTER_ASSUMED_COSTS")


def reconcile(root,at=None):
    at=stamp(at or datetime.now(timezone.utc))
    stream=Path(root)/"ameiva_supervised_stream.sqlite3"
    source=sqlite3.connect(stream.resolve().as_uri()+"?mode=ro",uri=True,timeout=1) if stream.exists() else None
    try:
        with closing(database(root)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            for key,raw,fp in db.execute("""SELECT c.id,c.payload,c.fingerprint FROM cases c
                    LEFT JOIN outcomes o ON o.id=c.id WHERE o.id IS NULL AND c.target<=?
                    ORDER BY c.target LIMIT 100""",((at-timedelta(seconds=10)).isoformat(),)):
                case=json.loads(raw)
                if digest(case)!=fp or case["policy"]!=POLICY:
                    raise ValueError("invalid frozen case")
                start=stamp(case["registered_at"])+timedelta(seconds=1)
                end=stamp(case["target"])+timedelta(seconds=1)
                entry=first_quote(source,case["contract_id"],start,at)
                exit_quote=first_quote(source,case["contract_id"],end,at)
                result=score(case,entry,exit_quote)
                if "early_at" in case:
                    result["ben_exit"]=ben.exit_comparison(source,case,entry,exit_quote,at)
                result.update(case_id=key,case_digest=fp)
                db.execute("INSERT INTO outcomes VALUES(?,?,?,?)",
                           (key,at.isoformat(),encode(result),digest(result)))
            states=Counter()
            comparisons=[]
            net=[]; stress=[]; attribution=Counter()
            for key,raw,fp in db.execute("SELECT id,payload,fingerprint FROM outcomes WHERE observed<=?",(at.isoformat(),)):
                row=json.loads(raw)
                if digest(row)!=fp or row["case_id"]!=key:
                    raise ValueError("invalid outcome")
                if row.get("ben_exit",{}).get("status")=="HYPOTHETICAL_TWO_CONTRACTS":
                    comparisons.append(row["ben_exit"]["incremental_net"])
                states[row["status"]]+=1
                if row["status"]=="HYPOTHETICAL":
                    attribution[row["attribution"]]+=1
                    net.append(row["net"]);stress.append(row["double_cost_net"])
            events=db.execute("SELECT count(*) FROM memory WHERE observed<=?",(at.isoformat(),)).fetchone()[0]
            total=db.execute("SELECT count(*) FROM cases WHERE registered<=?",(at.isoformat(),)).fetchone()[0]
            return dict(asof=at.isoformat(),events=events,cases=total,pending=total-sum(states.values()),
                        outcomes=dict(states),error_attribution=dict(attribution),supervised_ledger_present=source is not None,
                        ben_exit_pairs=len(comparisons),ben_scaled_minus_fixed_mean=mean(comparisons) if comparisons else None,
                        resolved_only_mean=mean(net) if net else None,
                        double_cost_mean=mean(stress) if stress else None,
                        independent_review="REQUIRED",policy=POLICY,**FLAGS)
    finally:
        if source is not None:
            source.close()


def daily_errors(root, at):
    """Attribute mature R38 forecasts to direction and magnitude on common labels."""
    from astronaut_quant_r38 import db_path, VERSION
    path=db_path(root)
    if not path.exists():
        return {"status":"WAITING_FOR_FROZEN_FORECASTS"}
    sql="""SELECT f.symbol,f.target,f.payload,r.actual_log_return
           FROM frozen f JOIN resolved r ON f.symbol=r.symbol AND f.version=r.version
           AND f.target=r.target WHERE f.created_at<=? AND r.resolved_at<=? AND f.version=?
           ORDER BY f.target DESC,f.symbol"""
    errors=Counter()
    deltas=[]
    sample=[]
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True,timeout=1)) as db:
        for symbol,target,raw,y in db.execute(sql,(at.isoformat(),at.isoformat(),VERSION)):
            row=json.loads(raw)
            pred=row.get("median_log_return")
            baseline=row.get("unconditional_median_log_return")
            if not all(type(v) in (int,float) and math.isfinite(v) for v in (pred,y,baseline)):
                errors["NO_COMMON_POINT_PREDICTION"]+=1
                continue
            category=("FLAT" if y==0 or pred==0 else "DIRECTION" if y*pred<0 else
                      "OVERSHOOT" if abs(pred)>abs(y) else "UNDERSHOOT" if abs(pred)<abs(y) else "EXACT")
            errors[category]+=1
            deltas.append(abs(pred-y)-abs(baseline-y))
            if len(sample)<5:
                sample.append(dict(symbol=symbol,target=target,category=category,error=pred-y))
    return dict(counts=dict(errors),common_n=len(deltas),recent=sample,
                mae_minus_unconditional=mean(deltas) if deltas else None)


def stream_health(root,at):
    path=Path(root)/"ameiva_supervised_stream.sqlite3"
    if not path.exists():
        return {"status":"NO_SUPERVISED_LEDGER"}
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True,timeout=1)) as db:
        status=db.execute("SELECT state,at FROM health WHERE feed='opra' AND at<=? ORDER BY seq DESC LIMIT 1",
                          (at.isoformat(),)).fetchone()
        row=db.execute("""SELECT received,exchange_at,symbol FROM events WHERE feed='opra'
                       AND kind='q' AND received<=? ORDER BY seq DESC LIMIT 1""",(at.isoformat(),)).fetchone()
        return dict(status=status[0] if status else "NO_OPRA_SESSION_RECORD",
                    last_state_at=status[1] if status else None,
                    last_quote_at=row[1] if row else None,
                    receipt_age_s=(at-stamp(row[0])).total_seconds() if row else None,
                    complete_chain=False, independently_authenticated=False)


def run(root,at=None):
    at=stamp(at or datetime.now(timezone.utc))
    result=reconcile(root,at)
    from ameiva_preflight_r26 import opra_config
    result["opra_config"]=opra_config()["status"]
    for name,fn in (("daily_errors",daily_errors),("stream_health",stream_health),("chain_coverage",chain_coverage)):
        try:
            result[name]=fn(root,at)
        except (OSError,sqlite3.Error,ValueError,TypeError,KeyError) as exc:
            result[name]={"status":"BLOCKED","error":type(exc).__name__}
    return result


def replay(root):
    """Read-only reproducibility audit. Never fill missing cases or alter originals."""
    path=folder(root)/"shadow_r45.sqlite"
    stream=Path(root)/"ameiva_supervised_stream.sqlite3"
    if not path.exists():
        return dict(status="NO_SHADOW_DATABASE",**FLAGS)
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)) as db:
        source=sqlite3.connect(stream.resolve().as_uri()+"?mode=ro",uri=True) if stream.exists() else None
        try:
            db.execute("BEGIN")
            errors=Counter()
            checked=0
            days=Counter()
            missing=0
            manifest=sha256()
            for key,raw,fp in db.execute("SELECT id,payload,fingerprint FROM memory ORDER BY id"):
                row=json.loads(raw)
                if digest(row)!=fp or row["event_key"]!=key:
                    errors["MEMORY"]+=1
                manifest.update(fp.encode())
            for key,raw,fp,observed,result,rfp in db.execute("""SELECT c.id,c.payload,c.fingerprint,
                    o.observed,o.payload,o.fingerprint FROM cases c LEFT JOIN outcomes o ON c.id=o.id ORDER BY c.id"""):
                case=json.loads(raw)
                if (digest(case)!=fp or case["policy"]!=POLICY or
                    digest([POLICY,case["event_key"],case["horizon"]])!=key):
                    errors["CASE"]+=1
                    continue
                manifest.update(fp.encode())
                if not result:
                    continue
                checked+=1
                manifest.update(rfp.encode())
                actual=json.loads(result)
                at=stamp(observed)
                entry,exit_quote=[first_quote(source,case["contract_id"],stamp(case[k])+timedelta(seconds=1),at)
                                  for k in ("registered_at","target")]
                expected=score(case,entry,exit_quote)
                if expected["status"]=="HYPOTHETICAL":
                    days[case["registered_at"][:10]]+=expected["double_cost_net"]
                else:
                    missing+=1
                if "early_at" in case:
                    expected["ben_exit"]=ben.exit_comparison(source,case,entry,exit_quote,at)
                expected.update(case_id=key,case_digest=fp)
                if digest(actual)!=rfp or expected!=actual:
                    errors["OUTCOME"]+=1
            return dict(status="MISMATCH" if errors else "NO_SETTLEMENTS" if not checked else "REPLAY_MATCH",
                        distinct_entry_days=len(days),missing=missing,
                        positive_days_under_double_cost=sum(x>0 for x in days.values()),
                        checked=checked,errors=dict(errors),manifest_sha256=manifest.hexdigest(),**FLAGS)
        finally:
            if source is not None:
                source.close()


def chain_coverage(root,at):
    """Reconcile observed listings and provider snapshots by exact code and UTC day."""
    roster=Path(root)/"AstronautData"/"chains.sqlite"
    history=folder(root)/"moomoo_history.sqlite"
    if not roster.exists():
        return dict(status="WAITING_FOR_LISTINGS",complete_chain=False)
    with closing(sqlite3.connect(roster.resolve().as_uri()+"?mode=ro",uri=True,timeout=1)) as db:
        day=db.execute("SELECT max(day) FROM listed WHERE first_seen<=?",(at.isoformat(),)).fetchone()[0]
        listed=dict(db.execute("SELECT code,symbol FROM listed WHERE day=? AND first_seen<=?",(day,at.isoformat())))
    observed=set()
    if history.exists() and day:
        with closing(sqlite3.connect(history.resolve().as_uri()+"?mode=ro",uri=True,timeout=1)) as db:
            for code,raw in db.execute("SELECT code,payload FROM snapshots WHERE received_at>=? AND received_at<=? AND provider_at>=? AND provider_at<=?",
                                       (day,min(at.isoformat(),day+'T23:59:59.999999+00:00'),day,at.isoformat())):
                record=json.loads(raw)
                b,a=record.get("bid_price"),record.get("ask_price")
                if (record.get("code")==code and record.get("underlying")==listed.get(code)
                        and code in listed and b and a and 0<b<a):
                    observed.add(code)
    return dict(status="OBSERVED_SUBSET",day=day,listed=len(listed),two_sided=len(observed),
                missing=len(listed)-len(observed),by_symbol=dict(Counter(listed[c] for c in observed)),
                listed_by_symbol=dict(Counter(listed.values())),complete_chain=False,exchange_authenticated=False)
