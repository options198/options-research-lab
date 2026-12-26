"""P0 historical research only. No broker or order entry."""
import argparse
import csv
import hashlib
import json
import math
import re
import statistics
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from opend_coverage import universe

NY = ZoneInfo("America/New_York")
SYMBOLS = tuple(code[3:] for code in universe())
ROOT = Path.home() / "AstronautData"
REPORT = "positioning-first100.json"


def minute(value):
    stamp = datetime.fromisoformat(value)
    if stamp.tzinfo is None:
        raise ValueError("offset required")
    local = stamp.astimezone(NY)
    return local.date().isoformat(), local.hour * 60 + local.minute - 570


def positive(value):
    x = float(value)
    if not math.isfinite(x) or x <= 0:
        raise ValueError("invalid price or quantity")
    return x


def load_day(folder):
    """One full regular session of mapped decimal-price CSV per directory."""
    date = folder.name
    if datetime.strptime(date, "%Y-%m-%d").weekday() >= 5:
        raise ValueError("weekend")
    bars = defaultdict(dict)
    flow = defaultdict(lambda: defaultdict(lambda: [0., 0., 0]))
    with (folder / "ohlcv-1m.csv").open(newline="") as f:
        for row in csv.DictReader(f):
            s = row["symbol"]
            day, m = minute(row["ts_event"])
            if day != date or not 0 <= m < 390 or s not in SYMBOLS:
                continue
            if m in bars[s]:
                raise ValueError("duplicate stock bar")
            o,h,l,c = (positive(row[k]) for k in ("open","high","low","close"))
            if not l <= min(o,c) <= max(o,c) <= h:
                raise ValueError("invalid OHLC")
            bars[s][m] = o,h,l,c
    seen = set()
    with (folder / "tcbbo.csv").open(newline="") as f:
        for row in csv.DictReader(f):
            match = re.fullmatch(r"([A-Z]+) *(\d{6})C\d{8}", row["symbol"])
            if not match or match[1] not in SYMBOLS:
                continue
            s = match[1]
            day, m = minute(row["ts_recv"])
            if day != date or not 0 <= m < 390:
                continue
            key = (row["symbol"],row["ts_recv"],row["sequence"],row["publisher_id"])
            if key in seen:
                raise ValueError("duplicate trade key")
            seen.add(key)
            if not row["bid_px_00"] or not row["ask_px_00"]:
                continue
            b,a,p = (float(row[k]) for k in ("bid_px_00","ask_px_00","price"))
            if not (0 < b <= p <= a < math.inf and b < a and (a-b)/a <= .15):
                continue
            size = int(row["size"])
            if size <= 0:
                raise ValueError("bad trade size")
            amount = size * p * 100
            bucket = flow[s][m]
            if p == a:
                bucket[0] += amount
                bucket[2] += 1
            elif p == b:
                bucket[1] += amount
    return bars,flow


def setup(s, date, bars, flow, allowed=None):
    """First trigger per symbol-day. All selection inputs end at signal close."""
    high = 0
    for t in range(390-30):
        if t not in bars:
            break
        high = max(high,bars[t][1])
        close = bars[t][3]
        if t < 34 or close < high * .997 or (allowed is not None and t not in allowed):
            continue
        window = range(t-4,t+1)
        ask,bid,n = map(sum, zip(*(flow.get(i,(0,0,0)) for i in window)))
        baseline = sum(flow.get(i,(0,))[0] for i in range(t-34,t-4))/6
        if baseline <= 0 or ask < max(100000,3*baseline,2*bid) or n < 5:
            continue
        level = sum(bars[i][3]*flow.get(i,(0,))[0] for i in window)/ask
        if level >= close:
            continue
        return dict(symbol=s,date=date,minute=t,level=level,high=high,
                    ask_usd=ask,bid_usd=bid,ratio=ask/baseline,signal_close=close)


def score(event, bars):
    t,level = event["minute"],event["level"]
    end = t + 30
    if any(i not in bars for i in range(t+1,end+1)):
        return dict(status="UNRESOLVED")
    result = dict(status="NO_RETEST",forward_bps=10000*(bars[end][3]/bars[t+1][0]-1))
    stop = level*.997
    touched = False
    for i in range(t+1,t+16):
        _,_,low,close = bars[i]
        if low <= stop:
            return dict(result,status="INVALIDATED")
        touched |= low <= level
        if touched and close > level:
            entry = bars[i+1][0]
            if not stop < entry < event["high"]:
                return dict(result,status="GAP_PASS")
            for j in range(i+1,end+1):
                o,h,l,c = bars[j]
                if o <= stop or o >= event["high"]:
                    price = o
                    break
                if l <= stop:
                    price = stop
                    break
                if h >= event["high"]:
                    price = event["high"]
                    break
                price = c
            return dict(result,status="ENTERED",entry_minute=i+1,exit_minute=j,
                        entry=entry,exit=price,net_stock_bps=10000*(price/entry-1)-10)
    return result


def replay(days):
    rows = {s:dict(priority="P0",sessions=0,flow_days=0,signals=0) for s in SYMBOLS}
    ledger = []
    for date,bars,flow in days:
        events = []
        for s in SYMBOLS:
            series = bars.get(s,{})
            rows[s]["sessions"] += int(bool(series))
            rows[s]["flow_days"] += int(bool(flow.get(s)))
            event = setup(s,date,series,flow.get(s,{}))
            if event:
                events.append((event,series))
        for e,series in sorted(events,key=lambda pair:(pair[0]["minute"],pair[0]["symbol"])):
            rows[e["symbol"]]["signals"] += 1
            ledger.append(dict(e,**score(e,series)))
            if len(ledger) == 100:
                break
        if len(ledger) == 100:
            break
    pnl = [e["net_stock_bps"] for e in ledger if e["status"]=="ENTERED"]
    return dict(study="call-pressure-v1",research_only=True,execution_authorized=False,
                institutional_identity="UNKNOWN",rows=rows,ledger=ledger,
                count=len(ledger),entries=len(pnl),unresolved=sum(e["status"]=="UNRESOLVED" for e in ledger),
                mean_net_stock_bps=statistics.mean(pnl) if pnl else None,
                option_pnl=None,generated=datetime.now(timezone.utc).isoformat())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("directory",type=Path)
    parser.add_argument("--out",type=Path,default=ROOT/REPORT)
    args = parser.parse_args()
    if not args.directory.is_dir():
        parser.error("missing input directory")
    hashes = {}
    def days():
        for folder in sorted(args.directory.iterdir()):
            if folder.is_dir() and re.fullmatch(r"\d{4}-\d{2}-\d{2}",folder.name):
                for name in ("ohlcv-1m.csv","tcbbo.csv"):
                    with (folder/name).open("rb") as f:
                        hashes[folder.name+"/"+name] = hashlib.file_digest(f,"sha256").hexdigest()
                yield folder.name,*load_day(folder)
    report = replay(days())
    report["inputs"] = hashes
    args.out.parent.mkdir(parents=True,exist_ok=True)
    tmp = args.out.with_suffix(".tmp")
    tmp.write_text(json.dumps(report,indent=2,allow_nan=False),encoding="utf8")
    tmp.replace(args.out)
    print({k:v for k,v in report.items() if k not in ("rows","inputs","ledger")})


if __name__ == "__main__":
    main()
