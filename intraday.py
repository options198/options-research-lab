"""Cboe interval CSV staging + fixed one-minute-lag baseline. No order routing."""
import csv,json,argparse,math,hashlib,statistics
from collections import defaultdict,Counter
from datetime import datetime,date,time,timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
from historical import number
ET=ZoneInfo('America/New_York')

def stage(path,symbol):
    quotes={}; spots=defaultdict(list); bad=Counter()
    with open(path,encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f)
        required={'underlying_symbol','root','quote_datetime','expiration','strike','option_type','bid','ask','bid_size','ask_size','underlying_bid','underlying_ask'}
        if not required.issubset(reader.fieldnames or []): raise ValueError('invalid Cboe schema')
        for r in reader:
            if r['underlying_symbol']!=symbol: continue
            try:
                if r['root']!=symbol or r['option_type'] not in ('C','P'): raise ValueError('nonstandard root/type')
                t=datetime.strptime(r['quote_datetime'],'%Y-%m-%d %H:%M:%S').replace(tzinfo=ET)
                exp=date.fromisoformat(r['expiration']); strike,bid,ask,ub,ua=map(number,(r['strike'],r['bid'],r['ask'],r['underlying_bid'],r['underlying_ask']))
                bs,az=int(r['bid_size']),int(r['ask_size'])
                if not (time(9,30)<=t.time()<=time(16) and t.second==0 and exp>=t.date() and strike>0 and 0<=bid<=ask and ask>0 and 0<ub<=ua and min(bs,az)>=0): raise ValueError('invalid quote')
            except (ValueError,KeyError,TypeError) as e: bad[str(e)]+=1; continue
            k=(exp,strike,r['option_type']); key=(t,k)
            if key in quotes: raise ValueError('duplicate quote')
            quotes[key]=(bid,ask,bs,az); spots[t].append((ub+ua)/2)
    if not quotes: raise ValueError('no valid rows')
    # Do not infer a spot from inconsistent underlying quotes across contracts.
    spot={t:statistics.median(v) for t,v in spots.items() if max(v)-min(v)<=.01}
    return quotes,spot,dict(bad)

def replay(quotes,spots,sessions):
    if sessions!=sorted(set(sessions)): raise ValueError('calendar must be unique and sorted')
    days={t.date() for t,k in quotes}
    if not days.issubset(set(sessions)): raise ValueError('unexpected session')
    bytime=defaultdict(list)
    for (t,k),q in quotes.items(): bytime[t].append((k,q))
    def liquid(q):
        bid,ask,bs,az=q
        return bid>0 and min(bs,az)>=1 and 2*(ask-bid)/(ask+bid)<=.12
    result={}
    for policy in ('always_call','always_put','30min_momentum','30min_reversal'):
        records=[]
        for d in sessions:
            signal=datetime.combine(d,time(11,30),ET); entry=signal+timedelta(minutes=1); exit=entry+timedelta(hours=1); past=signal-timedelta(minutes=30)
            r={'day':str(d)}
            if signal not in spots or past not in spots: r['status']='MISSING_SIGNAL'; records.append(r); continue
            mom=math.log(spots[signal]/spots[past]); right='C' if mom>0 else 'P'; right={'always_call':'C','always_put':'P','30min_momentum':right,'30min_reversal':'P' if right=='C' else 'C'}[policy]
            candidates=[(k,q) for k,q in bytime[signal] if 2<=(k[0]-d).days<=21 and k[2]==right and liquid(q)]
            if not candidates: r['status']='PASS_NO_CONTRACT'; records.append(r); continue
            k,q=min(candidates,key=lambda x:(abs(math.log(x[0][1]/spots[signal])),abs((x[0][0]-d).days-7),x[0]))
            r['contract']=[str(k[0]),k[1],k[2]]; a=quotes.get((entry,k)); b=quotes.get((exit,k))
            if a is None or not liquid(a): r['status']='UNRESOLVED_ENTRY'; records.append(r); continue
            if b is None or (b[0]>0 and b[2]<1): r['status']='UNRESOLVED_EXIT'; records.append(r); continue
            cost=(a[1]+.01)*100+.65; proceeds=max(0,b[0]-.01)*100-.65 if b[0] else 0
            r.update(status='QUOTE_PROXY' if b[0] else 'ZERO_BID_MARK',pnl=proceeds-cost,net_return=(proceeds-cost)/cost); records.append(r)
        pnls=[r['pnl'] for r in records if 'pnl' in r]
        result[policy]={'counts':dict(Counter(r['status'] for r in records)),'resolved':len(pnls),'net_pnl_one_contract':round(sum(pnls),2),'win_rate':sum(x>0 for x in pnls)/len(pnls) if pnls else None,'records':records}
    return result

def main():
    p=argparse.ArgumentParser(); p.add_argument('csv'); p.add_argument('--symbol',required=True); p.add_argument('--calendar',required=True); p.add_argument('--source',required=True,choices=['cboe_interval','synthetic_interval']); p.add_argument('--out',required=True); a=p.parse_args()
    q,s,bad=stage(a.csv,a.symbol); sessions=[date.fromisoformat(d) for d in Path(a.calendar).read_text().splitlines()]; result=replay(q,s,sessions)
    with open(a.csv,'rb') as f: h=hashlib.file_digest(f,'sha256').hexdigest()
    report={'mode':a.source,'input_sha256':h,'accepted_quotes':len(q),'rejected':bad,'sessions':len(sessions),'strategies':result,'production_authorized':False,'warning':'Snapshot research, not tick-level fills. Quote last-change time unavailable; historical instantaneous availability assumption, not actual delayed file delivery. No verified standard-deliverable mapping or exchange hours. One-minute data required; missing intervals unresolved. No validated edge.'}
    Path(a.out).write_text(json.dumps(report,indent=2,allow_nan=False))
if __name__=='__main__': main()
