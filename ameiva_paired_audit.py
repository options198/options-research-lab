"""Paired walk-forward challenger audit; historical research, never trading approval."""
import argparse
import hashlib
import json
import math
import random
from collections import defaultdict
from statistics import mean
from pathlib import Path
from event_forecast import stamp, walk_forward
from session_clock import EquitySessionClock

MODES=("unconditional","price_only","catalyst")
METRICS=("brier","crps")
VERSION="AMEIVA_PAIRED_AUDIT_R1"

def audit(trace, *, block_days=5, replicates=2000, seed=71, min_days=60):
    """Average paired loss differences by UTC event day, then resample contiguous event-day blocks.

    Positive baseline-minus-challenger improvement is favorable. Bonferroni
    intervals cover the four prespecified comparisons. They are exploratory:
    clustered events, overlapping outcomes and nonstationarity may invalidate
    bootstrap assumptions. No automatic promotion.
    """
    if not 1<=block_days<=20 or not 100<=replicates<=10000 or min_days<30:
        raise ValueError("invalid fixed audit configuration")
    grouped=defaultdict(list)
    ids=set()
    for row in trace:
        key=row["id"]
        if key in ids:
            raise ValueError("duplicate opportunity ID")
        ids.add(key)
        if "scores" not in row:
            continue
        scores=row["scores"]
        vector=[]
        for mode in MODES[1:]:
            for metric in METRICS:
                base=scores["unconditional"][metric]
                alt=scores[mode][metric]
                if any(isinstance(x,bool) or not isinstance(x,(int,float)) or not math.isfinite(x) or x<0 for x in (base,alt)):
                    raise ValueError("invalid paired loss")
                vector.append(base-alt)
        grouped[stamp(row["decision_at"]).date()].append(vector)
    days=sorted(grouped)
    n=len(days)
    common=sum(len(v) for v in grouped.values())
    result={"schema":VERSION,"opportunities":len(trace),"common_cases":common,
            "common_days":n,"excluded_cases":len(trace)-common,
            "common_case_fraction":common/len(trace) if trace else None,
            "block_days":block_days,"replicates":replicates,"seed":seed,
            "min_days":min_days,"comparisons":{},"independent_validation":False,
            "promotion_authorized":False,"decision":"PASS"}
    if n<max(min_days,2*block_days):
        return dict(result,status="INSUFFICIENT_COMMON_DAYS")
    vectors=[[mean(v[j] for v in grouped[day]) for j in range(4)] for day in days]
    rng=random.Random(seed)
    samples=[[] for _ in range(4)]
    for _ in range(replicates):
        indices=[]
        while len(indices)<n:
            start=rng.randrange(n-block_days+1)
            indices.extend(range(start,start+block_days))
        indices=indices[:n]
        for j in range(4):
            samples[j].append(mean(vectors[i][j] for i in indices))
    # Four planned contrasts, family-wise nominal 95% intervals.
    tail=.05/(2*4)
    for j,(mode,metric) in enumerate((m,k) for m in MODES[1:] for k in METRICS):
        ordered=sorted(samples[j])
        low=ordered[math.floor(tail*(replicates-1))]
        high=ordered[math.ceil((1-tail)*(replicates-1))]
        result["comparisons"][mode+":"+metric]={
            "mean_daily_loss_improvement":mean(v[j] for v in vectors),
            "adjusted_interval":[low,high],
            "positive_lower_bound":low>0}
    return dict(result,status="EXPLORATORY_PAIRED_AUDIT",
                limitations=["Common sample may select easy opportunities; inspect coverage.",
                    "Blocks are consecutive observed event days, not calendar days.",
                    "Adjustment covers four contrasts for one horizon only, not other experiments.",
                    "No execution prices, trading returns or independent data authentication."])

def run(rows, *, test_start, test_end, horizon, data_kind):
    if data_kind not in ("HISTORICAL_RECONSTRUCTION","SYNTHETIC"):
        raise ValueError("historical research or synthetic fixtures only")
    start,end=stamp(test_start),stamp(test_end)
    if start>=end:
        raise ValueError("invalid holdout interval")
    # Keep all causal training records but exclude opportunities after the frozen window.
    eligible=[r for r in rows if stamp(r["decision_at"])<end]
    clock=EquitySessionClock()
    replay=walk_forward(eligible,horizon,test_start=test_start,clock=clock)
    # Outcomes must have matured by the predeclared evaluation cutoff.
    by_id={r["id"]:r for r in eligible}
    if len(by_id)!=len(eligible):
        raise ValueError("duplicate event ID")
    for item in replay["trace"]:
        try:
            matured=stamp(by_id[item["id"]]["outcomes"][str(horizon)]["available_at"])<=end
        except (KeyError,ValueError,TypeError,AttributeError):
            matured=False
        if not matured:
            item.pop("scores",None)
            item["actual_log_return"]=None
    result=audit(replay["trace"])
    result.update(data_kind=data_kind,test_start=test_start,test_end=test_end,horizon=horizon,
                  input_sha256=hashlib.sha256(json.dumps(rows,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest(),
                  missing_outcomes=sum(r["actual_log_return"] is None for r in replay["trace"]),
                  trace=replay["trace"])
    return result

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("panel")
    parser.add_argument("--test-start",required=True)
    parser.add_argument("--test-end",required=True)
    parser.add_argument("--horizon",required=True,type=int,choices=(60,390,780))
    parser.add_argument("--data-kind",required=True,choices=("HISTORICAL_RECONSTRUCTION","SYNTHETIC"))
    parser.add_argument("--out",required=True)
    args=parser.parse_args()
    rows=json.loads(Path(args.panel).read_text(encoding="utf-8"))
    result=run(rows,test_start=args.test_start,test_end=args.test_end,horizon=args.horizon,data_kind=args.data_kind)
    with Path(args.out).open("x",encoding="utf-8") as handle:
        json.dump(result,handle,indent=2,allow_nan=False)
