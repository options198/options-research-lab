"""Matched ablation, same candidates and evaluation dates as v0.4."""
import argparse,json,math
from pathlib import Path
import numpy as np
from alpha import feature_at,matured,predict,choose,MIN_TRAIN,RIDGE
from real_study import load,summarize
from historical import replay

def contract_features(q,rv):
    if q is None or q.iv is None or not 0<q.iv<=3: return None
    return np.array([q.iv,q.iv-rv,math.log(q.strike/q.spot),q.dte/365,q.spread])

def fixed_cost(rec,slip):
    if not rec['trade'] or 'pnl' not in rec: return dict(rec)
    cost=rec['base_cost']+(slip-.01)*100
    proceeds=max(0,rec['exit_bid']-slip)*100-.65 if rec['exit_bid']>0 else 0
    return dict(rec,pnl=proceeds-cost,net_return=(proceeds-cost)/cost)

def run(path):
    rows,days,audit=load(path); idx={(q.day,q.contract):q for q in rows}; spot={q.day:q.spot for q in rows}; base=replay(rows,days,'SPY',slip=.01)['strategies']; by={k:{r['signal']:r for r in v['records']} for k,v in base.items()}; panel=[]
    for i in range(5,len(days)-2,2):
        d=days[i]; x=feature_at(spot,days,i)
        if x is None: continue
        c,p=[by[k][d] for k in ('always_call','always_put')]; cf=[contract_features(idx.get((d,r.get('contract'))),x[3]) for r in (c,p)]
        y=[c['net_return'],p['net_return']] if 'net_return' in c and 'net_return' in p else None
        panel.append(dict(day=d,exit=days[i+2],x=x,cf=cf,y=y,C=c,P=p,momentum=by['five_day_momentum'][d],reversal=by['five_day_reversal'][d]))
    policies={k:[] for k in ('calls','puts','momentum','reversal','ridge_frozen','ridge_matched','ridge_contract')}; traces=[]
    for r in panel:
        train=matured(panel,r['day']); matched=[t for t in train if all(f is not None for f in t['cf'])]
        if len(train)<MIN_TRAIN: continue
        p=predict(train,r['x']); m=None; a=None
        if len(matched)>=MIN_TRAIN and all(f is not None for f in r['cf']):
            m=predict(matched,r['x']); a=[]
            for j in range(2):
                ts=[{'x':np.r_[t['x'],t['cf'][j]],'y':[t['y'][j]]} for t in matched]
                a.append(float(predict(ts,np.r_[r['x'],r['cf'][j]])[0]))
        choices={'calls':'C','puts':'P','momentum':'momentum','reversal':'reversal','ridge_frozen':choose(p),'ridge_matched':choose(m) if m is not None else None,'ridge_contract':choose(a) if a is not None else None}
        for k,side in choices.items():
            rec=dict(signal=r['day'],status='PASS',pnl=0.,net_return=0.,trade=False) if side is None else dict(r[side],trade=True)
            if rec['trade'] and 'pnl' in rec:
                en=idx[rec['entry_session'],rec['contract']]; ex=idx[rec['exit_session'],rec['contract']]; rec.update(base_cost=(en.ask+.01)*100+.65,exit_bid=ex.bid)
            policies[k].append(rec)
        traces.append(dict(signal=r['day'],last_training_exit=max(t['exit'] for t in train),training_slots=len(train),matched_slots=len(matched),choices=choices,predicted_returns={'frozen':p.tolist(),'matched':m.tolist() if m is not None else None,'contract':a}))
    def agg(recs):
        trades=[r for r in recs if r['trade']]; complete=all('pnl' in r for r in recs); return dict(summarize(trades),slots=len(recs),passes=len(recs)-len(trades),mean_pnl_per_slot=sum(r['pnl'] for r in recs)/len(recs) if recs and complete else None)
    def paired(a,b):
        if not a or any('pnl' not in x or 'pnl' not in y for x,y in zip(a,b)): return None
        d=np.array([x['pnl']-y['pnl'] for x,y in zip(a,b)]); n=len(d); rng=np.random.default_rng(194); ix=(rng.integers(n,size=(5000,math.ceil(n/5),1))+np.arange(5)).reshape(5000,-1)[:,:n]%n
        return {'mean_difference_per_slot':float(d.mean()),'descriptive_95pct_block_interval':np.quantile(d[ix].mean(1),[.025,.975]).tolist()}
    return dict(study='Exploratory ablation on previously examined 2022 sample; no independent holdout',archive_sha256=audit['archive_sha256'],features=['iv','iv_minus_rv20','log_strike_spot','dte_years','relative_spread'],ridge_penalty=RIDGE,slots=len(traces),first=traces[0]['signal'],last=traces[-1]['signal'],causality=all(t['last_training_exit']<t['signal'] for t in traces),policies={k:agg(v) for k,v in policies.items()},stress_fixed_decisions={str(s):{k:agg([fixed_cost(r,s) for r in v]) for k,v in policies.items()} for s in (.05,.10)},paired_contract_vs_matched=paired(policies['ridge_contract'],policies['ridge_matched']),paired_contract_vs_reversal=paired(policies['ridge_contract'],policies['reversal']),traces=traces,live_authorized=False,limitations=['Vendor IV flag not retained by v0.3 loader; finite IV range check only','Same near-money candidates as v0.4; not full chain optimization','Daily quotes not executable fills; exact availability unverified','Small previously inspected sample; descriptive intervals only'])
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('archive');p.add_argument('--out',required=True);a=p.parse_args();Path(a.out).write_text(json.dumps(run(a.archive),indent=2,allow_nan=False))
