"""Research-only contract return model. No order routing. Python 3.10+."""
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta, time
from zoneinfo import ZoneInfo
from collections import defaultdict
import csv, math, statistics, json, argparse, hashlib

ET = ZoneInfo('America/New_York')
VERSION = '0.1.0'
FEATURES = ('moneyness','dte','iv','momentum','relative_strength','realized_vol','spread')
SCALES = (.035, 7., .20, .012, .012, .20, .08)

def timestamp(s):
    t=datetime.fromisoformat(s.replace('Z','+00:00'))
    if t.tzinfo is None: raise ValueError('timezone required')
    return t

@dataclass(frozen=True)
class Quote:
    asof: datetime
    quote_at: datetime
    feature_at: datetime
    symbol: str
    contract: str
    right: str
    expiry: datetime
    spot: float
    strike: float
    bid: float
    ask: float
    bid_size: int
    ask_size: int
    iv: float
    momentum: float
    relative_strength: float
    realized_vol: float
    regime: str
    source: str
    @property
    def dte(self): return (self.expiry-self.asof).total_seconds()/86400
    @property
    def spread(self): return (self.ask-self.bid)/((self.ask+self.bid)/2) if self.ask+self.bid>0 else math.inf
    @property
    def features(self): return (math.log(self.strike/self.spot),self.dte,self.iv,self.momentum,self.relative_strength,self.realized_vol,self.spread)
    @property
    def day(self): return self.asof.astimezone(ET).date()
    def valid(self):
        values=(self.spot,self.strike,self.bid,self.ask,self.iv,self.momentum,self.relative_strength,self.realized_vol)
        return (all(map(math.isfinite,values)) and self.spot>0 and self.strike>0 and 0<=self.bid<=self.ask and self.ask>0 and self.bid_size>=0 and self.ask_size>=0 and self.iv>0 and self.realized_vol>=0 and self.right in ('C','P') and self.asof<self.expiry and timedelta(0)<=self.asof-self.quote_at<=timedelta(seconds=60) and timedelta(0)<=self.asof-self.feature_at<=timedelta(minutes=5) and self.source in ('opra','synthetic') and self.regime in ('up','down','range'))

def load(path):
    out=[]; seen=set()
    with open(path,newline='') as f:
        for n,r in enumerate(csv.DictReader(f),2):
            try:
                q=Quote(**{k:(timestamp(v) if k in ('asof','quote_at','feature_at','expiry') else float(v) if k in ('spot','strike','bid','ask','iv','momentum','relative_strength','realized_vol') else int(v) if k in ('bid_size','ask_size') else v) for k,v in r.items()})
                if not q.valid(): raise ValueError('invalid/stale quote or features')
                key=(q.contract,q.asof)
                if key in seen: raise ValueError('duplicate contract timestamp')
                seen.add(key); out.append(q)
            except Exception as e: raise ValueError(f'row {n}: {e}') from e
    if len({q.source for q in out})>1: raise ValueError('never mix simulated and real data')
    return sorted(out,key=lambda q:(q.asof,q.contract))

@dataclass(frozen=True)
class Config:
    horizon_minutes: int=60
    decision_hour_et: int=11
    decision_minute_et: int=30
    max_spread: float=.12
    min_dte: float=2
    max_dte: float=21
    fee_per_side: float=.65
    slippage_per_share: float=.01
    min_days: int=30
    max_days: int=100
    max_distance: float=2.
    min_mean_return: float=.05
    max_tail_loss: float=.55

@dataclass(frozen=True)
class Outcome:
    entry: Quote
    exit: Quote
    ret: float
    pnl: float

def eligible(q,c):
    return q.asof.astimezone(ET).time()==time(c.decision_hour_et,c.decision_minute_et) and q.valid() and q.bid>0 and q.ask_size>=1 and q.bid_size>=1 and q.spread<=c.max_spread and c.min_dte<=q.dte<=c.max_dte

def realized(a,b,c):
    # Buy at ask plus slippage, sell at bid less slippage; 100-share standard contracts only.
    cost=(a.ask+c.slippage_per_share)*100+c.fee_per_side
    proceeds=max(0,b.bid-c.slippage_per_share)*100-c.fee_per_side
    # If no bid, value the position at zero, no exit commission; not proof of a fill.
    if b.bid==0: proceeds=0.
    return Outcome(a,b,(proceeds-cost)/cost,proceeds-cost)

def label(rows,c):
    index={(q.contract,q.asof):q for q in rows}; out={}; missing=set()
    for a in rows:
        if not eligible(a,c): continue
        target=a.asof+timedelta(minutes=c.horizon_minutes)
        if target.astimezone(ET).date()!=a.day or target>=a.expiry: continue
        b=index.get((a.contract,target))
        if b is None or (b.bid>0 and b.bid_size<1) or (a.symbol,a.strike,a.right,a.expiry)!=(b.symbol,b.strike,b.right,b.expiry):
            missing.add((a.contract,a.asof)); continue
        out[(a.contract,a.asof)]=realized(a,b,c)
    return out,missing

def distance(a,b):
    return math.sqrt(sum(((x-y)/s)**2 for x,y,s in zip(a.features,b.features,SCALES))/len(SCALES))

def estimate(q,history,c):
    if not eligible(q,c): return {'status':'PASS','reason':'liquidity or expiry filter'}
    # One nearest observation per prior session, not hundreds of correlated contracts.
    days={}
    for o in history:
        a=o.entry
        if o.exit.asof>=q.asof or a.day>=q.day or (a.symbol,a.right,a.regime,a.source)!=(q.symbol,q.right,q.regime,q.source): continue
        d=distance(a,q)
        if d<=c.max_distance and (a.day not in days or d<days[a.day][0]): days[a.day]=(d,o)
    nearest=sorted(days.values(),key=lambda x:x[0])[:c.max_days]
    n=len(nearest)
    if n<c.min_days: return {'status':'PASS','reason':'insufficient comparable prior sessions','sample_days':n}
    r=sorted(o.ret for _,o in nearest); mean=statistics.mean(r); p=sum(x>0 for x in r)/n
    tail=statistics.mean(r[:max(1,math.ceil(.1*n))]); sd=statistics.stdev(r)
    # Heuristic uncertainty penalty, not a statistically valid confidence bound.
    score=mean-sd/math.sqrt(n)
    ok=score>c.min_mean_return and tail>=-c.max_tail_loss
    return {'status':'RESEARCH_CANDIDATE' if ok else 'PASS','sample_days':n,'empirical_profit_frequency':p,'mean_net_return':mean,'worst_decile_mean':tail,'uncertainty_penalized_score':score,'reason':'research threshold met' if ok else 'return or tail-risk threshold failed'}

def replay(rows,c):
    outcomes,missing=label(rows,c); hist=list(outcomes.values()); groups=defaultdict(list)
    for q in rows: groups[q.asof].append(q)
    records=[]; last_exit=None; pnl=0.; peak=0.; drawdown=0.; wins=0; losses=0; missing_selected=0; n=0; brier=[]; baseline=[]
    for t,qs in sorted(groups.items()):
        if last_exit is not None and t<=last_exit: continue
        # No access to the candidate's future outcome during selection.
        candidates=[]
        for q in qs:
            e=estimate(q,hist,c)
            if e['status']=='RESEARCH_CANDIDATE': candidates.append((e['uncertainty_penalized_score'],q.contract,q,e))
        if not candidates: continue
        _,_,q,e=max(candidates,key=lambda x:(x[0],x[1])); last_exit=t+timedelta(minutes=c.horizon_minutes)
        o=outcomes.get((q.contract,t)); rec={'asof':t.isoformat(),'contract':q.contract,**e}
        if o is None:
            missing_selected+=1; rec['outcome']='UNRESOLVED'; records.append(rec); continue
        n+=1; pnl+=o.pnl; peak=max(peak,pnl); drawdown=max(drawdown,peak-pnl)
        wins+=o.pnl>0; losses+=o.pnl<0
        brier.append((e['empirical_profit_frequency']-(o.ret>0))**2)
        baseline.append((.5-(o.ret>0))**2)
        rec.update(net_pnl=o.pnl,net_return=o.ret); records.append(rec)
    gross_win=sum(r.get('net_pnl',0) for r in records if r.get('net_pnl',0)>0)
    gross_loss=-sum(r.get('net_pnl',0) for r in records if r.get('net_pnl',0)<0)
    return {'version':VERSION,'mode':'SYNTHETIC_SOFTWARE_TEST' if rows and rows[0].source=='synthetic' else 'HISTORICAL_RESEARCH_ONLY','production_authorized':False,'config':asdict(c),'rows':len(rows),'labeled_outcomes':len(outcomes),'missing_candidate_exits':len(missing),'selected_unresolved':missing_selected,'resolved_trades':n,'net_pnl_one_contract':round(pnl,2),'win_rate':wins/n if n else None,'profit_factor':gross_win/gross_loss if gross_loss else None,'max_dollar_drawdown':round(drawdown,2),'brier_score':statistics.mean(brier) if brier else None,'constant_50pct_brier':statistics.mean(baseline) if baseline else None,'records':records,'warning':'No validated edge. Missing outcomes can bias both training and results. No fills guaranteed; no portfolio capital model; source and feature provenance must be independently audited.'}

def main():
    p=argparse.ArgumentParser(); p.add_argument('csv'); p.add_argument('--out',default='report.json'); args=p.parse_args()
    rows=load(args.csv); report=replay(rows,Config()); report['input_sha256']=hashlib.sha256(open(args.csv,'rb').read()).hexdigest()
    with open(args.out,'w') as f: json.dump(report,f,indent=2,allow_nan=False)
    print(json.dumps({k:v for k,v in report.items() if k!='records'},indent=2))
if __name__=='__main__': main()
