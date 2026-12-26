"""Frozen R2 SPY EOD relationship tests. Original hypotheses, not Sam's exact strategy.
Uses licensed local sample; reports only aggregates; never redistributes quotes.
"""
import argparse, hashlib, io, json, math, statistics, zipfile
from datetime import date
from collections import Counter, defaultdict
from pathlib import Path
import pandas as pd

EXPECTED_SHA="8517b069f4d41e44f950dc79a3cdab694359b0fae91664190011e39dd8e48b76"
SPLIT="2022-10-01"
COLS="contract underlying expiration type strike style quote_date bid bid_size ask ask_size quote_time underlying_close settlement_time".split()

def load_spy(archive):
    with open(archive,"rb") as f: digest=hashlib.file_digest(f,"sha256").hexdigest()
    if digest!=EXPECTED_SHA:
        raise ValueError("archive does not match previously audited frozen sample")
    quotes={}; spots={}; rejections=0; count=0; time_blanks=0
    with zipfile.ZipFile(archive) as z:
        m=json.loads(z.read("day_by_date/manifest.json"))
        files=sorted(m["files"],key=lambda x:x["name"])
        names=[x["name"] for x in files]
        if len(names)!=127 or len(set(names))!=127 or set("day_by_date/"+n for n in names)!=set(n for n in z.namelist() if n.endswith("_options.csv")):
            raise ValueError("manifest file set mismatch")
        days=[n[:10] for n in names]
        for x in files:
            data=z.read("day_by_date/"+x["name"])
            if len(data)!=x["bytes"] or hashlib.sha256(data).hexdigest()!=x["sha256"]:
                raise ValueError("daily content digest mismatch")
            df=pd.read_csv(io.BytesIO(data),usecols=COLS,dtype=str,keep_default_na=False)
            day=x["name"][:10]
            if len(df)!=x["rows"] or not df.quote_date.eq(day).all():
                raise ValueError("row count/date mismatch")
            count+=len(df); time_blanks+=int(df.quote_time.eq("").sum())
            sub=df[df.underlying.eq("SPY")]
            if sub.contract.duplicated().any(): raise ValueError("duplicate contract")
            by={}
            for r in sub.to_dict("records"):
                try:
                    exp=r["expiration"]; dte=(date.fromisoformat(exp)-date.fromisoformat(day)).days
                    if not 0<=dte<=21: continue
                    strike,spot,bid,ask=map(float,(r["strike"],r["underlying_close"],r["bid"],r["ask"]))
                    bs,az=int(r["bid_size"]),int(r["ask_size"])
                    side={"call":"C","put":"P"}[r["type"].lower()]
                    contract=r["contract"].replace(" ","")
                    if contract!=f"SPY{date.fromisoformat(exp):%y%m%d}{side}{round(strike*1000):08d}" or r["style"]!="A" or r["settlement_time"]!="PM":
                        raise ValueError()
                    if not all(map(math.isfinite,(strike,spot,bid,ask))) or not (strike>0 and spot>0 and 0<=bid<=ask and ask>0 and min(bs,az)>=0):
                        raise ValueError()
                    if day in spots and abs(spots[day]-spot)>1e-6: raise RuntimeError("inconsistent underlying close")
                    spots[day]=spot
                    if contract in by: raise RuntimeError("duplicate normalized ID")
                    by[contract]=(contract,exp,side,strike,spot,bid,ask,bs,az)
                except (ValueError,KeyError,OverflowError): rejections+=1
            quotes[day]=by
        if count!=m["rows_total"]: raise ValueError("manifest total mismatch")
    return days,quotes,spots,{"archive_sha256":digest,"verified_files":len(days),"all_rows":count,
      "blank_quote_time_rows":time_blanks,"accepted_spy_0_21dte":sum(map(len,quotes.values())),"rejected_spy_0_21dte":rejections,
      "calendar":"manifest dates previously checked against XNYS; not independently rechecked here"}

def liquid(q):
    return q[5]>0 and min(q[7],q[8])>=1 and (q[6]-q[5])/((q[5]+q[6])/2)<=.12
def moneyness(q): return math.log(q[3]/q[4])
def expiry_dte(q,day): return (date.fromisoformat(q[1])-date.fromisoformat(day)).days

def select_pair(rows,day,entry,target,side,h):
    # Everything here is signal-day observable, apart from predetermined exchange-calendar dates.
    good=[q for q in rows if q[2]==side and q[1]>target and liquid(q) and abs(moneyness(q))<=.05]
    if h=="H01":
        a=[q for q in good if 2<=expiry_dte(q,entry)<=5]
        b=[q for q in good if 7<=expiry_dte(q,entry)<=14]
    elif h=="H03":
        a=[q for q in good if 4<=expiry_dte(q,entry)<=14 and q[6]<1]
        b=[q for q in good if 4<=expiry_dte(q,entry)<=14 and q[6]>=1]
    else: raise ValueError("unknown hypothesis")
    for qa in sorted(a,key=lambda q:(abs(moneyness(q)),expiry_dte(q,entry),q[0])):
        eligible=[qb for qb in b if abs(moneyness(qb)-moneyness(qa))<=.02 and (h!="H03" or qa[1]==qb[1])]
        if eligible:
            qb=min(eligible,key=lambda q:(abs(moneyness(q)-moneyness(qa)),abs(expiry_dte(q,entry)-10),q[0]))
            return qa[0],qb[0]
    return None

def return_proxy(inq,outq,slip):
    if inq is None or not liquid(inq) or outq is None or (outq[5]>0 and outq[7]<1):
        return None
    cost=(inq[6]+slip)*100+.65
    proceeds=max(0,(outq[5]-slip)*100-.65) if outq[5]>0 else 0
    return (proceeds-cost)/cost

def summarize(records):
    exact=[r for r in records if r["status"]=="RESOLVED"]
    a=[r["candidate"] for r in exact]; b=[r["baseline"] for r in exact]
    mean=lambda x: statistics.mean(x) if x else None
    return {"slots":len(records),"statuses":dict(Counter(r["status"] for r in records)),
      "resolved":len(exact),"candidate_mean_net_pct":None if not a else round(mean(a)*100,4),
      "baseline_mean_net_pct":None if not b else round(mean(b)*100,4),
      "paired_excess_pp":None if not a else round(mean([x-y for x,y in zip(a,b)])*100,4),
      "candidate_win_rate":None if not a else sum(x>0 for x in a)/len(a),
      "baseline_win_rate":None if not b else sum(x>0 for x in b)/len(b),
      "candidate_total_losses":sum(x<=-1 for x in a),"baseline_total_losses":sum(x<=-1 for x in b),
      "candidate_median_net_pct":None if not a else round(statistics.median(a)*100,4),
      "baseline_median_net_pct":None if not b else round(statistics.median(b)*100,4)}

def replay(days,quotes,spots):
    result={}
    for h in ("H01","H03"):
        frozen=[]
        for i in range(5,len(days)-2,2):
            day,entry,target=days[i:i+3]
            segment="Q3" if target<SPLIT else "Q4" if day>=SPLIT else "EMBARGO"
            if segment=="EMBARGO": continue
            if day not in spots or days[i-5] not in spots:
                frozen.append((day,entry,target,segment,None,"MISSING_SIGNAL"));continue
            side="C" if spots[day]>spots[days[i-5]] else "P"
            pair=select_pair(quotes[day].values(),day,entry,target,side,h)
            frozen.append((day,entry,target,segment,pair,None if pair else "PASS_NO_MATCH"))
        result[h]={}
        for slip in (.01,.05,.10):
            rows=[]
            for day,entry,target,segment,pair,status in frozen:
                r={"segment":segment,"status":status}
                if pair:
                    a,b=(return_proxy(quotes[entry].get(c),quotes[target].get(c),slip) for c in pair)
                    if a is None or b is None:r["status"]="UNRESOLVED_PAIR"
                    else:r.update(status="RESOLVED",candidate=a,baseline=b)
                rows.append(r)
            result[h][str(slip)]={s:summarize([r for r in rows if s=="ALL" or r["segment"]==s]) for s in ("ALL","Q3","Q4")}
    return result

def run(path):
    days,quotes,spots,audit=load_spy(path)
    return {"study":"R2 preregistered SPY daily quote-proxy contrast; exploratory not independent",
            "audit":audit,"results":replay(days,quotes,spots),"execution_authorized":False,
            "decision":"PASS","production_authorized":False,
            "limitations":["Archive used in previous research; Q4 not independent holdout.","No quote times; prior close selection, next close entry and next close exit are proxies only.",
            "No 0DTE, exact Sam trades, catalyst, intraday or causal replication.","Costs are assumptions; matching only moneyness/liquidity, not delta/IV.",
            "Unresolved pairs shown; resolved estimates conditional, no promotion."]}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("archive");p.add_argument("--out",required=True)
    a=p.parse_args();report=run(a.archive)
    Path(a.out).write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print(json.dumps(report,indent=2))
