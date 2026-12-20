"""Read private local copies of the Dubach mirror EOD options and underlying parquet files.
No inferred quote timestamps or verified deliverables. SPY only for frozen holdout compatibility.
"""
import hashlib,math
from pathlib import Path
from datetime import date
from collections import Counter
from historical import DailyQuote
import pandas as pd
import exchange_calendars as xc

def digest(path):
    with Path(path).open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def normalize(options,underlying,year):
    options=options.copy()
    underlying=underlying.copy()
    if "date" not in underlying.columns and underlying.index.name=="date":
        underlying=underlying.reset_index()
    if not {"date","close"}.issubset(underlying.columns):
        raise ValueError("underlying schema requires date and unadjusted close")
    if not {"contract_id","symbol","expiration","strike","type","date","bid","ask","bid_size","ask_size","implied_volatility"}.issubset(options.columns):
        raise ValueError("unsupported options schema")
    underlying["day"]=pd.to_datetime(underlying["date"]).dt.date
    if underlying.day.duplicated().any():raise ValueError("duplicate underlying date")
    spot={str(d):float(c) for d,c in zip(underlying.day,underlying.close)}
    days=[d.strftime("%Y-%m-%d") for d in xc.get_calendar("XNYS").sessions_in_range(f"{year}-01-01",f"{year}-12-31")]
    if any(d not in spot or not math.isfinite(spot[d]) or spot[d]<=0 for d in days):
        raise ValueError("missing or invalid underlying session close")
    opts=options.loc[options.symbol.eq("SPY")].copy()
    opts["day"]=pd.to_datetime(opts.date).dt.date
    opts["exp"]=pd.to_datetime(opts.expiration).dt.date
    if not set(map(str,opts.day)).issubset(days):raise ValueError("option date outside requested exchange year")
    if opts.contract_id.isna().any():raise ValueError("missing contract")
    opts["contract_id"]=opts.contract_id.astype(str).str.strip()
    if opts.contract_id.eq("").any():raise ValueError("blank contract")
    if opts.duplicated(["day","contract_id"]).any():raise ValueError("duplicate option/date")
    rejects=Counter();out=[]
    for r in opts.itertuples(index=False):
        try:
            day=str(r.day);expiry=str(r.exp);dte=(r.exp-r.day).days
            if not 0<=dte<=21:continue
            right={"call":"C","put":"P","c":"C","p":"P"}[str(r.type).lower()]
            strike,bid,ask,bs,az=map(float,(r.strike,r.bid,r.ask,r.bid_size,r.ask_size))
            cid=str(r.contract_id).replace(" ","")
            if not all(math.isfinite(v) for v in (strike,bid,ask,bs,az)):raise ValueError("nonfinite")
            if cid!=f"SPY{r.exp:%y%m%d}{right}{round(strike*1000):08d}":raise ValueError("contract identity")
            if not (strike>0 and 0<=bid<=ask and ask>0 and bs>=0 and az>=0 and bs.is_integer() and az.is_integer()):raise ValueError("invalid quote")
            iv=float(r.implied_volatility) if pd.notna(r.implied_volatility) else None
            if iv is not None and (not math.isfinite(iv) or iv<=0):iv=None
            out.append(DailyQuote(day,"SPY",cid,expiry,right,strike,spot[day],bid,ask,int(bs),int(az),iv,"dubach_mirror_eod_unverified"))
        except (ValueError,TypeError,KeyError,OverflowError) as exc:rejects[str(exc)]+=1
    if not out:raise ValueError("no accepted observations")
    return out,days,{"accepted":len(out),"rejected":dict(rejects),"sessions_with_options":len({q.day for q in out}),
                     "source":"Dubach preservation mirror; research only","independent_authentication":False}

def download(year,directory,*,rights_confirmed=False,opener=None):
    """Fetch only the two public mirror files; keep raw data out of Git."""
    if not rights_confirmed:raise ValueError("review source data rights before acquisition")
    if year not in range(2023,2026):raise ValueError("supported holdout years 2023-2025")
    import os,tempfile
    from urllib.request import Request,urlopen
    opener=opener or urlopen
    directory=Path(directory);directory.mkdir(parents=True,exist_ok=True)
    base="https://raw.githubusercontent.com/anahatsingh-ui/options-dataset-hist/main/spy/"
    results=[]
    for filename in (f"options_{year}.parquet","underlying_prices.parquet"):
        target=directory/filename
        if target.exists():raise FileExistsError("existing data preserved: "+filename)
        temporary=None
        try:
            with tempfile.NamedTemporaryFile(dir=directory,delete=False) as out:
                temporary=Path(out.name);total=0
                with opener(Request(base+filename,headers={"User-Agent":"Ameiva-Private-Research/1.0"}),timeout=60) as response:
                    while chunk:=response.read(1024*1024):
                        total+=len(chunk)
                        if total>200_000_000:raise ValueError("file exceeds acquisition limit")
                        out.write(chunk)
            with temporary.open("rb") as raw:
                if raw.read(4)!=b"PAR1":raise ValueError("not a parquet file")
                raw.seek(-4,2)
                if raw.read(4)!=b"PAR1":raise ValueError("incomplete parquet file")
            os.link(temporary,target)
            results.append({"file":filename,"bytes":total,"sha256":digest(target),"source":base+filename})
        finally:
            if temporary is not None:temporary.unlink(missing_ok=True)
    return {"files":results,"independent_authentication":False}

def load(options_file,underlying_file,year):
    rows,days,audit=normalize(pd.read_parquet(options_file),pd.read_parquet(underlying_file),year)
    audit.update(options_sha256=digest(options_file),underlying_sha256=digest(underlying_file))
    return rows,days,audit

if __name__=="__main__":
    import argparse,json
    from real_study import load as load_training
    from ameiva_holdout import evaluate
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("training_archive");p.add_argument("options_parquet");p.add_argument("underlying_parquet")
    p.add_argument("--year",required=True,type=int);p.add_argument("--out",required=True)
    a=p.parse_args()
    train,days,training_audit=load_training(a.training_archive)
    test,testdays,test_audit=load(a.options_parquet,a.underlying_parquet,a.year)
    result=evaluate(train,days,test,testdays)
    result.update(training_audit=training_audit,holdout_audit=test_audit)
    with Path(a.out).open("x",encoding="utf-8") as f:json.dump(result,f,indent=2,allow_nan=False)
