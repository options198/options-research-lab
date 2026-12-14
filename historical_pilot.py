"""Read-only historical market-data pilot. Default mode estimates cost only.
No live feed, order routing, or automatic downloads. Raw data stays local.
"""
import argparse
import hashlib
import json
import math
import os
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

def request_plan(day, symbols, stock_dataset=None):
    d = date.fromisoformat(day)
    if d.weekday() >= 5:
        raise ValueError("choose a weekday; verify exchange calendar separately")
    if not symbols or len(symbols)>5 or len(set(symbols))!=len(symbols):
        raise ValueError("one to five distinct symbols required")
    if any(not s.isascii() or not s.isalpha() or not s.isupper() or len(s)>6 for s in symbols):
        raise ValueError("standard uppercase equity/ETF roots only")
    start = d.isoformat()+"T00:00:00Z"
    end = (d+timedelta(days=1)).isoformat()+"T00:00:00Z"
    base = dict(dataset="OPRA.PILLAR", symbols=[s+".OPT" for s in symbols],
                stype_in="parent", start=start, end=end)
    plan = [dict(base,schema=s) for s in ("definition","cbbo-1m","statistics")]
    if stock_dataset:
        plan.append(dict(dataset=stock_dataset,symbols=list(symbols),stype_in="raw_symbol",
                         start=start,end=end,schema="ohlcv-1m"))
    return plan

def estimate(client, plan):
    results=[]
    for p in plan:
        cost=float(client.metadata.get_cost(**p))
        if not math.isfinite(cost) or cost<0:
            raise ValueError("invalid vendor cost")
        results.append(dict(request=p,estimated_usd=cost))
    return results

def gate(estimates, cap, rights_confirmed):
    if rights_confirmed is not True:
        raise ValueError("confirm provider license permits intended storage and research")
    if cap is None or not math.isfinite(cap) or cap<0:
        raise ValueError("explicit nonnegative estimate cap required")
    total=sum(x["estimated_usd"] for x in estimates)
    if not math.isfinite(total) or total>cap:
        raise ValueError("estimate exceeds approved cap")
    return total

def sha256(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda:f.read(1024*1024),b""):
            h.update(block)
    return h.hexdigest()

def acquire(client, estimates, out, *, cap, rights_confirmed):
    # Estimates are NOT a provider-enforced billing limit. No retries.
    total=gate(estimates,cap,rights_confirmed)
    out=Path(out)
    out.mkdir(parents=True,exist_ok=False)
    manifest=dict(status="INCOMPLETE",estimated_usd=total,
                  created_at=datetime.now(timezone.utc).isoformat(),
                  promotion_authorized=False,live_authorized=False,
                  files=[],requests=estimates)
    def save():
        tmp=out/"manifest.tmp"
        tmp.write_text(json.dumps(manifest,indent=2),encoding="utf-8")
        tmp.replace(out/"manifest.json")
    save()
    for i,item in enumerate(estimates):
        p=item["request"]
        # Recheck current estimate before each request; abort on upward drift.
        fresh=estimate(client,[p])[0]["estimated_usd"]
        if fresh>item["estimated_usd"]+1e-9:
            raise RuntimeError("vendor estimate increased; stop and reauthorize")
        name=f"{i:02d}_{p['schema']}.dbn.zst"
        path=out/name
        client.timeseries.get_range(**p,path=path)
        if not path.is_file() or path.stat().st_size==0:
            raise RuntimeError("missing/empty downloaded file")
        manifest["files"].append(dict(file=name,bytes=path.stat().st_size,sha256=sha256(path)))
        save()
    manifest["status"]="RAW_ACQUIRED_UNVALIDATED"
    save()
    return manifest

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--day",default="2024-06-27")
    parser.add_argument("--symbols",nargs="+",default=["SPY","MU"])
    parser.add_argument("--stock-dataset",help="optional entitled equities dataset code")
    parser.add_argument("--download",action="store_true")
    parser.add_argument("--rights-confirmed",action="store_true")
    parser.add_argument("--max-estimate-usd",type=float)
    parser.add_argument("--out",type=Path)
    args=parser.parse_args()
    plan=request_plan(args.day,args.symbols,args.stock_dataset)
    if args.download and (args.out is None or not args.rights_confirmed or args.max_estimate_usd is None):
        parser.error("download requires output directory, rights confirmation and explicit estimate cap")
    if args.download and args.out.exists():
        parser.error("output directory already exists")
    if not os.environ.get("DATABENTO_API_KEY"):
        parser.error("set DATABENTO_API_KEY securely in local environment")
    import databento as db
    client=db.Historical()
    costs=estimate(client,plan)
    print(json.dumps(dict(requests=costs,total_estimated_usd=sum(x["estimated_usd"] for x in costs),
                          download_requested=args.download,live_authorized=False),indent=2))
    if args.download:
        acquire(client,costs,args.out,cap=args.max_estimate_usd,rights_confirmed=args.rights_confirmed)

if __name__=="__main__":
    main()
