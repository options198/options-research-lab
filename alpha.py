"""Exploratory paired SPY walk-forward study, never production-authorized."""
import argparse,json,math
from pathlib import Path
import numpy as np
from real_study import load,summarize
from historical import replay
MIN_TRAIN=20
RIDGE=10.
def feature_at(spot,days,i):
    if i<20 or any(d not in spot for d in days[i-20:i+1]): return None
    a=np.log([spot[d] for d in days[i-20:i+1]])
    return np.array([a[-1]-a[-2],a[-1]-a[-6],a[-1]-a[0],np.std(np.diff(a),ddof=1)*math.sqrt(252),a[-1]-max(a)])
def matured(panel,day): return [r for r in panel if r['exit']<day and r['y'] is not None]
def predict(train,x):
    a=np.array([r['x'] for r in train]); y=np.array([r['y'] for r in train]); mu=a.mean(0); sd=a.std(0); sd[sd<1e-12]=1
    z=np.column_stack([np.ones(len(a)),(a-mu)/sd]); beta=np.linalg.solve(z.T@z+np.diag([0]+[RIDGE]*a.shape[1]),z.T@y)
    return np.r_[1,(x-mu)/sd]@beta
def choose(p): return ('C' if p[0]>=p[1] else 'P') if max(p)>0 else None
def regime(x): return ('C' if x[1]>0 else 'P') if x[1]*x[2]>0 else None
def compare(rows,days,slip):
    base=replay(rows,days,'SPY',slip=slip)['strategies']; spot={q.day:q.spot for q in rows if q.symbol=='SPY'}
    by={k:{r['signal']:r for r in v['records']} for k,v in base.items()}; panel=[]
    for i in range(5,len(days)-2,2):
        x=feature_at(spot,days,i)
        if x is None: continue
        d=days[i]; c,p=by['always_call'][d],by['always_put'][d]; y=[c['net_return'],p['net_return']] if 'net_return' in c and 'net_return' in p else None
        panel.append(dict(day=d,exit=days[i+2],x=x,y=y,C=c,P=p,momentum=by['five_day_momentum'][d],reversal=by['five_day_reversal'][d]))
    policies={k:[] for k in ('calls','puts','momentum','reversal','regime_filter','ridge_select')}; traces=[]
    for r in panel:
        train=matured(panel,r['day'])
        if len(train)<MIN_TRAIN: continue
        x=r['x']; pred=predict(train,x); choices={'calls':'C','puts':'P','momentum':'momentum','reversal':'reversal','regime_filter':regime(x),'ridge_select':choose(pred)}
        for k,side in choices.items():
            rec=dict(signal=r['day'],status='PASS',pnl=0.,net_return=0.,trade=False) if side is None else dict(r[side],trade=True)
            policies[k].append(rec)
        traces.append(dict(signal=r['day'],last_training_exit=max(t['exit'] for t in train),training_slots=len(train)))
    def agg(rec):
        trades=[r for r in rec if r['trade']]; result=summarize(trades); complete=all('pnl' in r for r in rec)
        return dict(result,slots=len(rec),passes=len(rec)-len(trades),mean_pnl_per_slot=sum(r['pnl'] for r in rec)/len(rec) if rec and complete else None,mean_return_per_slot=sum(r['net_return'] for r in rec)/len(rec) if rec and complete else None)
    def paired(a,b):
        if not a or len(a)!=len(b) or any(x['signal']!=y['signal'] or 'pnl' not in x or 'pnl' not in y for x,y in zip(a,b)): return None
        d=np.array([x['pnl']-y['pnl'] for x,y in zip(a,b)]); rng=np.random.default_rng(194); n=len(d); L=5
        ix=(rng.integers(n,size=(5000,math.ceil(n/L),1))+np.arange(L)).reshape(5000,-1)[:,:n]%n
        return dict(mean_dollar_difference_per_slot=float(d.mean()),descriptive_95pct_block_interval=np.quantile(d[ix].mean(1),[.025,.975]).tolist(),slots=n)
    return dict(feature_slots=len(panel),evaluation_slots=len(traces),first_evaluation=traces[0]['signal'] if traces else None,last_evaluation=traces[-1]['signal'] if traces else None,causality_audit=all(t['last_training_exit']<t['signal'] for t in traces),policies={k:agg(v) for k,v in policies.items()},paired_vs_momentum={k:paired(policies[k],policies['momentum']) for k in ('regime_filter','ridge_select')},paired_vs_calls={k:paired(policies[k],policies['calls']) for k in ('regime_filter','ridge_select')})
def run(archive):
    rows,days,audit=load(archive)
    return dict(study='Exploratory v0.4 walk-forward; previously inspected sample, not independent holdout',features=['r1','r5','r20','rv20','drawdown20'],ridge_penalty=RIDGE,min_training_slots=MIN_TRAIN,archive_sha256=audit['archive_sha256'],results={str(s):compare(rows,days,s) for s in (.01,.05)},live_authorized=False,limitations=['Daily quote proxies, availability and age unknown','Already examined six-month sample; no independent holdout','Descriptive intervals, no multiplicity adjustment','One contract, not capital-normalized; PASS zero per slot','Cost scenarios refit models separately','Missing paired labels excluded from training; missing evaluation outcomes flagged','Deliverables and execution unverified'])
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('archive');p.add_argument('--out',required=True);a=p.parse_args();Path(a.out).write_text(json.dumps(run(a.archive),indent=2,allow_nan=False))
