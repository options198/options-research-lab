"""Synthetic integration demonstration; not a backtest."""
import json, sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent/"tests"))
from test_empirical_contract import setup
from empirical_contract import research_rank
if __name__=="__main__":
    a,q,m,c=setup()
    report={"data":"SYNTHETIC_ONLY","results":[]}
    for h in (60,1440,2880):
        r=research_rank(a,q,m,c,h)
        report["results"].append(dict(horizon=h,status=r["status"],decision=r["decision"],forecast_mean=r["forecast"].get("mean_log_return"),matched_days=r["forecast"].get("matched_days"),ranked=[{k:v for k,v in x.items() if k!="paths"} for x in r["ranked"]],candidates=r["research_candidates"],rejected=r["rejected"]))
    print(json.dumps(report,indent=2,allow_nan=False))
