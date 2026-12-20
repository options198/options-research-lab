"""One-session shadow experiment. Frozen adjusted-close returns, never trade signals."""
from collections import Counter, defaultdict
from contextlib import closing
from datetime import timedelta
import json
import math
import sqlite3
from statistics import mean

from ameiva_integrity import stamp
from astronaut_recovery_r39 import digest
from astronaut_research_cache import folder

VERSION = "R46_DIRECTION_1"
MIN_DAYS = 20
FLAGS = dict(decision="PASS",execution_authorized=False,calibrated=False,
             independent_validation=False,promotion_authorized=False)


def setup(db):
    db.execute("""CREATE TABLE IF NOT EXISTS learn_plan(
        version TEXT,symbol TEXT,target TEXT,created TEXT,payload TEXT,hash TEXT,
        PRIMARY KEY(version,symbol,target))""")
    db.execute("""CREATE TABLE IF NOT EXISTS learn_actual(
        version TEXT,symbol TEXT,target TEXT,observed TEXT,actual REAL,status TEXT,source TEXT,
        PRIMARY KEY(version,symbol,target))""")
    db.execute("""CREATE TABLE IF NOT EXISTS learn_review(
        version TEXT,symbol TEXT,target TEXT,completed TEXT,vote TEXT,receipt TEXT,
        PRIMARY KEY(version,symbol,target))""")


def sign(x):
    return 1 if x>0 else -1 if x<0 else 0


def catalyst(root,symbol,at):
    path=folder(root)/"shadow_r45.sqlite"
    if not path.exists():
        return None
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True,timeout=.25)) as db:
        rec=db.execute("""SELECT payload,fingerprint FROM memory
            WHERE symbol=? AND observed BETWEEN ? AND ? ORDER BY observed DESC,id LIMIT 1""",
            (symbol,(at-timedelta(hours=24)).isoformat(),at.isoformat())).fetchone()
    if rec:
        row=json.loads(rec[0])
        if (digest(row)==rec[1] and row.get("symbol")==symbol and
                at-timedelta(hours=24)<=stamp(row["decision_at"])<=stamp(row["observed"])<=at
                and row.get("expectation_reaction") in ("DIVERGENCE","DIVERGENCE_GUIDANCE_CONFLICT","ALIGNED")
                and row.get("reaction_sign") in (-1,1)):
            return row


def signals(model,context):
    # Symmetric experimental scores, not historically calibrated probabilities.
    b=model["benbsp"]
    a=model["analogs"]["1"]
    votes={}
    for name,key,field,status in (("trend","trend","trend_spread","RESEARCH"),
            ("relative","relative_strength","residual","ALIGNED_BETA_RESIDUAL"),
            ("structure","benbsp","direction","STRUCTURE_RESEARCH")):
        r=model[key]
        if r.get("status")==status and r.get(field) and math.isfinite(r[field]):
            votes[name]=.5+.1*sign(r[field])
    if a.get("status")=="STOCK_ANALOG_RESEARCH":
        votes["analog"]=min(.7,max(.3,a["historical_up_fraction"]))
    if context:
        votes["reaction_"+context["expectation_reaction"].lower()]=.5+.1*context["reaction_sign"]
    return votes,b.get("regime","UNKNOWN")


def resolved(db,asof):
    sql="""SELECT p.target,p.payload,p.hash,a.actual,a.status,r.vote FROM learn_plan p
           JOIN learn_actual a USING(version,symbol,target)
           LEFT JOIN learn_review r ON r.version=p.version AND r.symbol=p.symbol
             AND r.target=p.target AND r.completed<=?
           WHERE p.version=? AND p.created<=? AND a.observed<=?
           ORDER BY p.target,p.symbol"""
    for day,raw,fp,y,status,vote in db.execute(sql,(asof,VERSION,asof,asof)):
        plan=json.loads(raw)
        if digest(plan)!=fp:
            raise ValueError("forecast integrity")
        yield day,plan,y,status,vote


def estimate(votes,regime,history):
    """Use one loss contribution per target day and signal, within regime."""
    scores={k:defaultdict(list) for k in votes}
    for day,plan,y,status,_ in history:
        if status!="MATURE" or plan["regime"]!=regime:
            continue
        for k in votes.keys() & plan["votes"].keys():
            scores[k][day].append(.25-(plan["votes"][k]-int(y>0))**2)
    weights={}; support={}
    for k,by_day in scores.items():
        days=sorted(by_day)[-120:]
        support[k]=len(days)
        # Shrink toward equal weights, bound every multiplier to [0.5, 1.5].
        advantage=sum(mean(by_day[d]) for d in days)/(40+len(days))
        weights[k]=1+max(-.5,min(.5,10*advantage)) if len(days)>=MIN_DAYS else 1.
    def blend(exclude=None):
        keys=[k for k in votes if k!=exclude]
        return sum(votes[k]*weights[k] for k in keys)/sum(weights[k] for k in keys) if keys else .5
    arms={"neutral":.5,"equal":mean(votes.values()) if votes else .5,"adaptive":blend()}
    arms.update({"without_"+k:blend(k) for k in votes})
    return arms,weights,support


def track(root,db,model,data,at,cal):
    setup(db)
    s=model["symbol"]
    if data["symbol"]!=s or model["history_fingerprint"]!=data["fingerprint"]:
        return
    days=data["days"]
    prices=dict(zip(days,map(float,data["prices"])))
    basis=days[-1]
    capture=stamp(data["captured_at"])
    if not capture<=stamp(model["computed_at"])<=at or model["last_session"]!=basis:
        return
    sql="""SELECT p.target,p.created,p.payload,p.hash FROM learn_plan p
        LEFT JOIN learn_actual a USING(version,symbol,target)
        WHERE p.symbol=? AND p.version=? AND p.target<=? AND p.created<=? AND a.target IS NULL"""
    for target,created,raw,fp in db.execute(sql,(s,VERSION,basis,at.isoformat())).fetchall():
        plan=json.loads(raw)
        if digest(plan)!=fp:
            raise ValueError("forecast integrity")
        if not stamp(created)<cal.session_open(target).to_pydatetime() or capture<cal.session_close(target).to_pydatetime():
            continue
        if target not in prices or plan["basis"] not in prices:
            status,y="MISSING_BARS",None
        elif plan["close"]!=prices[plan["basis"]]:
            status,y="REVISED_BASIS",None
        else:
            status,y="MATURE",math.log(prices[target]/plan["close"])
        db.execute("INSERT OR IGNORE INTO learn_actual VALUES(?,?,?,?,?,?,?)",
                   (VERSION,s,target,at.isoformat(),y,status,data["fingerprint"]))
    target=cal.next_session(basis).date().isoformat()
    cutoff=cal.session_close(basis).to_pydatetime()
    if not cutoff<=capture<=at<cal.session_open(target).to_pydatetime():
        return
    prior=db.execute("SELECT payload,hash FROM learn_plan WHERE version=? AND symbol=? AND target=?",
                     (VERSION,s,target)).fetchone()
    if prior:
        plan=json.loads(prior[0])
        if (digest(plan)!=prior[1] or plan["source"]!=data["fingerprint"] or
                plan["symbol"]!=s or plan["target"]!=target):
            return
    else:
        context=catalyst(root,s,at)
        votes,regime=signals(model,context)
        if not votes:
            return
        # All tickers share the same training boundary, independent of worker order.
        arms,weights,support=estimate(votes,regime,resolved(db,cutoff.isoformat()))
        plan=dict(symbol=s,basis=basis,close=prices[basis],target=target,regime=regime,
                  version=VERSION,source=data["fingerprint"],model_hash=digest(model),
                  event=context["event_key"] if context else None,weights=weights,
                  votes=votes,arms=arms,training_days=support,cutoff=cutoff.isoformat(),**FLAGS)
        db.execute("INSERT OR IGNORE INTO learn_plan VALUES(?,?,?,?,?,?)",
                   (VERSION,s,target,at.isoformat(),json.dumps(plan,allow_nan=False),digest(plan)))
    model["learning"]=dict(target=target,forecast_hash=digest(plan),regime=plan["regime"],
                           experimental_up_score=plan["arms"]["adaptive"],
                           training_days=plan["training_days"],**FLAGS)


def review(root,model,at,vote,receipt,cal):
    """First accepted pre-open review only. No post-outcome reclassification."""
    ref=model.get("learning")
    if not ref or vote not in ("UP","DOWN","UNCERTAIN"):
        return False
    target=ref["target"]
    if at>=cal.session_open(target).to_pydatetime():
        return False
    key=(VERSION,model["symbol"],target)
    with closing(sqlite3.connect(folder(root)/"quant_prospective.sqlite",timeout=1)) as db,db:
        prior=db.execute("SELECT hash,created FROM learn_plan WHERE version=? AND symbol=? AND target=?",key).fetchone()
        if not prior or prior[0]!=ref["forecast_hash"] or stamp(prior[1])>at:
            return False
        return bool(db.execute("INSERT OR IGNORE INTO learn_review VALUES(?,?,?,?,?,?)",
                               (*key,at.isoformat(),vote,receipt)).rowcount)


def report(db,asof):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='learn_plan'").fetchone():
        return dict(status="WAITING",**FLAGS)
    total=db.execute("SELECT count(*) FROM learn_plan WHERE version=? AND created<=?",(VERSION,asof)).fetchone()[0]
    paired=defaultdict(lambda:defaultdict(list))
    states=Counter()
    reviews=Counter()
    recorded=db.execute("SELECT count(*) FROM learn_review WHERE version=? AND completed<=?",(VERSION,asof)).fetchone()[0]
    for day,p,y,status,vote in resolved(db,asof):
        states[status]+=1
        if status!="MATURE":
            continue
        actual=int(y>0)
        adaptive=p["arms"]["adaptive"]
        for k,value in p["arms"].items():
            if k!="adaptive":
                paired[k][day].append(((adaptive-actual)**2,(value-actual)**2))
        reviews[vote or "NO_REVIEW"]+=1
        if vote:
            amended=adaptive if vote=="UNCERTAIN" else .75*adaptive+.25*(.6 if vote=="UP" else .4)
            paired["qwen_plus_python_vs_python"][day].append(((amended-actual)**2,(adaptive-actual)**2))
    comparisons={}
    for k,groups in paired.items():
        left,right=[mean(mean(r[i] for r in sample) for sample in groups.values()) for i in (0,1)]
        comparisons[k]=dict(days=len(groups),n=sum(map(len,groups.values())),candidate_brier=left,
                            reference_brier=right,delta=left-right)
    return dict(status="RESEARCH_ONLY",frozen=total,pending=total-sum(states.values()),
                outcomes=dict(states),preopen_reviews=recorded,reviews=dict(reviews),comparisons=comparisons,**FLAGS)
