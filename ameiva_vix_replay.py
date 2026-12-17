"""Fixed-window VIX level forecasting experiment; no option returns or trade signals."""
import csv,io,hashlib,math,json,argparse
from datetime import date
from statistics import mean
from pathlib import Path

def run(raw):
    rows=[]
    for r in csv.DictReader(io.StringIO(raw)):
        d=date.fromisoformat(r["DATE"])
        c=float(r["CLOSE"])
        if not math.isfinite(c) or c<=0 or (rows and d<=rows[-1][0]):
            raise ValueError("invalid or unordered VIX observation")
        rows.append((d,c))
    source_rows=len(rows)
    from exchange_calendars import get_calendar
    calendar=get_calendar('XNYS')
    expected=[d.date() for d in calendar.sessions_in_range('2022-11-01','2025-12-31')]
    observed={d:c for d,c in rows if date(2022,11,1)<=d<date(2026,1,1)}
    missing=set(expected)-set(observed)
    if missing:raise ValueError('missing exchange sessions in research window')
    off_calendar=len(set(observed)-set(expected))
    rows=[(d,observed[d]) for d in expected]
    # Prespecified fixed coefficients, no tuning; forecast next observed close.
    # Use values through the signal day only. No claim about original release vintage.
    start,end=date(2023,1,1),date(2026,1,1)
    losses={k:[] for k in ("persistence","mean20","shrink20")}
    samples=[]
    for i in range(19,len(rows)-1):
        d,c=rows[i]
        target,y=rows[i+1]
        if not start<=d<end or target>=end:continue
        avg=mean(x[1] for x in rows[i-19:i+1])
        pred={"persistence":c,"mean20":avg,"shrink20":.9*c+.1*avg}
        for name,p in pred.items():
            losses[name].append((abs(p-y),(p-y)**2))
        samples.append((d,target))
    n=len(samples)
    if not n:raise ValueError("no eligible observations")
    return {"schema":"AMEIVA_VIX_LEVEL_R1","source":"Cboe VIX daily history mirror",
            "raw_utf8_sha256":hashlib.sha256(raw.encode()).hexdigest(),
            "source_rows":source_rows,"off_calendar_excluded":off_calendar,"test_slots":n,"first_signal":str(samples[0][0]),
            "last_target":str(samples[-1][1]),"metrics":{k:{"mae":mean(x[0] for x in v),
            "rmse":math.sqrt(mean(x[1] for x in v))} for k,v in losses.items()},
            "independent_validation":False,"option_contract_validation":False,"decision":"PASS",
            "limitations":["Retrospective daily close series; original publication vintage not established.",
                "Next XNYS session, not exact intraday timestamp. VIX is an index, not realized volatility or tradable option P&L.",
                "Fixed test window chosen for this experiment, not a third-party blind holdout.",
                "No trading costs or trade recommendations."]}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("csv");p.add_argument("--out",required=True);a=p.parse_args()
    raw=Path(a.csv).read_bytes().decode("utf-8-sig")
    with Path(a.out).open("x",encoding="utf-8") as f:json.dump(run(raw),f,indent=2,allow_nan=False)
