"""Locked EOD challenger evaluation on disjoint archives; no trading authorization."""
import argparse,json,math
from pathlib import Path
from alpha import feature_at,predict,choose,MIN_TRAIN
from historical import replay
from real_study import load,summarize

BASE_COST=.01
COSTS=(.01,.05,.10)
MIN_TEST_SLOTS=60

def check_windows(train_days,test_days):
    if not train_days or not test_days or max(train_days)>=min(test_days):
        raise ValueError("training and holdout must be strictly disjoint and chronological")
    if min(test_days)<="2022-12-30":
        raise ValueError("holdout overlaps or predates previously inspected 2022 development sample")

def panel(rows,days,slip):
    base=replay(rows,days,"SPY",slip=slip)["strategies"]
    by={k:{r["signal"]:r for r in v["records"]} for k,v in base.items()}
    spot={q.day:q.spot for q in rows if q.symbol=="SPY"}
    result=[]
    for i in range(5,len(days)-2,2):
        day=days[i]
        x=feature_at(spot,days,i)
        if x is None:
            continue
        c,p=by["always_call"][day],by["always_put"][day]
        result.append({"day":day,"exit":days[i+2],"x":x,"C":c,"P":p,
                       "momentum":by["five_day_momentum"][day],
                       "reversal":by["five_day_reversal"][day],
                       "y":[c["net_return"],p["net_return"]] if "net_return" in c and "net_return" in p else None})
    return result

def score_frozen(choices,records):
    result={}
    policies=("ridge","calls","puts","momentum","reversal")
    for policy in policies:
        output=[]
        for day,side in choices[policy]:
            if side is None:
                output.append({"signal":day,"status":"PASS","pnl":0.,"net_return":0.})
            else:
                output.append(records[day][side])
        resolved=sum("pnl" in r for r in output)
        trades=[r for r in output if r["status"]!="PASS"]
        result[policy]={"slots":len(output),"passes":len(output)-len(trades),
                        "unresolved":len(output)-resolved,"trade_summary":summarize(trades),
                        "mean_pnl_per_slot":sum(r["pnl"] for r in output)/len(output) if output and resolved==len(output) else None}
    return result

def evaluate(train_rows,train_days,test_rows,test_days):
    check_windows(train_days,test_days)
    training=[r for r in panel(train_rows,train_days,BASE_COST) if r["y"] is not None]
    if len(training)<MIN_TRAIN:
        raise ValueError("insufficient completed training slots")
    base=panel(test_rows,test_days,BASE_COST)
    choices={k:[] for k in ("ridge","calls","puts","momentum","reversal")}
    for row in base:
        day=row["day"]
        for name,side in (("ridge",choose(predict(training,row["x"]))),("calls","C"),("puts","P"),("momentum","momentum"),("reversal","reversal")):
            choices[name].append((day,side))
    stress={}
    for slip in COSTS:
        records={r["day"]:r for r in panel(test_rows,test_days,slip)}
        base_records={r["day"]:r for r in base}
        if set(records)!=set(base_records):
            raise ValueError("cost scenario changed opportunity set")
        for day,row in records.items():
            for side in ("C","P","momentum","reversal"):
                if row[side].get("contract")!=base_records[day][side].get("contract"):
                    raise ValueError("cost scenario changed selected contract")
        stress[str(slip)]=score_frozen(choices,records)
    return {"status":"HOLDOUT_REPLAY_RESEARCH_ONLY" if len(base)>=MIN_TEST_SLOTS else "INSUFFICIENT_HOLDOUT_SLOTS",
            "training_slots":len(training),"holdout_slots":len(base),"min_holdout_slots":MIN_TEST_SLOTS,
            "training_last_session":max(train_days),"holdout_first_session":min(test_days),
            "holdout_last_session":max(test_days),"cost_results":stress,
            "decisions_frozen_across_costs":True,"independent_validation":False,
            "live_authorized":False,"decision":"PASS",
            "limitations":["Archive quote proxies are not fills; precise availability and standard deliverables unverified.",
                           "No untouched-data or external-review attestation. A disjoint date range alone is not independent validation.",
                           "Fixed ridge fit on training archive; no tuning on holdout. First 20 test sessions used as feature warm-up."]}

def run(training_archive,holdout_archive):
    train,days,a=load(training_archive)
    test,test_days,b=load(holdout_archive)
    if a["archive_sha256"]==b["archive_sha256"]:
        raise ValueError("identical training and holdout archive")
    result=evaluate(train,days,test,test_days)
    return dict(result,training_archive_sha256=a["archive_sha256"],holdout_archive_sha256=b["archive_sha256"])

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("training_archive");p.add_argument("holdout_archive");p.add_argument("--out",required=True)
    a=p.parse_args()
    result=run(a.training_archive,a.holdout_archive)
    with Path(a.out).open("x",encoding="utf-8") as f:
        json.dump(result,f,indent=2,allow_nan=False)
