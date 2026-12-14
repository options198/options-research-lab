"""Research-only full short-dated chain scenario ranking."""
import argparse,json,math
from collections import defaultdict
from pathlib import Path
from datetime import date
import numpy as np
from scipy.special import ndtr
from chain_data import load,summarize
from alpha import feature_at

def bs(s,k,t,v,right):
    t=np.asarray(t); root=v*np.sqrt(np.maximum(t,1e-12)); d1=(np.log(s/k)+root**2/2)/root;d2=d1-root
    intrinsic=np.maximum(np.where(right=='C',s-k,k-s),0)
    return np.where(t>0,np.maximum(np.where(right=='C',s*ndtr(d1)-k*ndtr(d2),k*ndtr(-d2)-s*ndtr(-d1)),intrinsic),intrinsic)
def eligible(q,end):
    return 7<=q.dte<=21 and q.expiry>end and q.bid>0 and q.ask>=.50 and q.ask_size>=1 and q.bid_size>=1 and q.spread<=.12 and abs(math.log(q.strike/q.spot))<=.10 and q.iv is not None and .03<=q.iv<=3

def scenarios(panel,day,x):
    past=[r for r in panel if r['end']<day]
    if len(past)<20:return None,[]
    a=np.array([r['x'] for r in past]); sd=a.std(0);sd[sd<1e-9]=1
    ix=np.argsort(np.sum(((a-x)/sd)**2,axis=1),kind='stable')[:30]; used=[past[i] for i in ix]
    return np.array([r['y'] for r in used]),used

def rank(qs,paths,entry_gap,exit_gap):
    if not qs:return []
    s=qs[0].spot; k=np.array([q.strike for q in qs])[:,None]; iv=np.array([q.iv for q in qs])[:,None];t=np.array([q.dte for q in qs])[:,None]/365;right=np.array([q.right for q in qs])[:,None]
    mid=np.array([(q.bid+q.ask)/2 for q in qs])[:,None];spread=np.array([q.spread/2 for q in qs])[:,None];bias=mid-bs(s,k,t,iv,right)
    s1=s*np.exp(paths[:,0]);s2=s*np.exp(paths[:,1]);v1=np.clip(iv*np.exp(np.where(right=='C',paths[:,2],paths[:,4])),.03,3);v2=np.clip(iv*np.exp(np.where(right=='C',paths[:,3],paths[:,5])),.03,3)
    def mark(ss,tt,v):return np.maximum(bs(ss,k,tt,v,right)+bias,np.maximum(np.where(right=='C',ss-k,k-ss),0))
    cost=(mark(s1,t-entry_gap/365,v1)*(1+spread)+.01)*100+.65; proceeds=np.maximum(0,(mark(s2,t-exit_gap/365,v2)*(1-spread)-.01)*100-.65)
    pnl=proceeds-cost; ret=pnl/cost; quant=np.quantile(ret,[.05,.5,.95],axis=1);tail=np.sort(ret,axis=1)[:,:max(1,math.ceil(.1*len(paths)))].mean(1)
    out=[]
    for j,q in enumerate(qs):
        r=dict(contract=q.contract,right=q.right,dte=q.dte,mean_return=float(ret[j].mean()),pop=float((pnl[j]>0).mean()),p05=float(quant[0,j]),median=float(quant[1,j]),p95=float(quant[2,j]),tail10=float(tail[j]),mean_pnl=float(pnl[j].mean()),mean_entry=float(cost[j].mean()))
        r['candidate']=r['mean_return']>.03 and r['pop']>=.5 and r['tail10']>=-.8 and r['mean_entry']>=50
        out.append(r)
    return sorted(out,key=lambda r:(-r['mean_return'],r['contract']))

def actual(idx,c,a,b,slip=.01):
    if c is None:return dict(status='PASS',trade=False,pnl=0.,net_return=0.)
    r=dict(contract=c,trade=True); en=idx.get((a,c)); ex=idx.get((b,c))
    if en is None or en.ask_size<1 or en.bid<=0 or en.spread>.12:return dict(r,status='UNRESOLVED_ENTRY')
    if ex is None or (ex.bid>0 and ex.bid_size<1):return dict(r,status='UNRESOLVED_EXIT')
    cost=(en.ask+slip)*100+.65; p=max(0,(ex.bid-slip)*100-.65)-cost
    return dict(r,status='QUOTE_PROXY',pnl=p,net_return=p/cost,entry_cost=cost)

def agg(rs):
    tr=[r for r in rs if r['trade']];return dict(summarize(tr),slots=len(rs),passes=len(rs)-len(tr),unresolved=sum('pnl' not in r for r in rs),complete=all('pnl' in r for r in rs))

def run(path,baseline):
    rows,days,audit=load(path);by=defaultdict(list);idx={};spot={};surf={}
    for q in rows:by[q.day].append(q);idx[q.day,q.contract]=q;spot[q.day]=q.spot
    for d in days:
        surf[d]={}
        for r in ('C','P'):
            g=[q for q in by[d] if q.right==r and eligible(q,d)]
            if g:surf[d][r]=min(g,key=lambda q:(abs(math.log(q.strike/q.spot))+.002*abs(q.dte-14),q.contract)).iv
    panel=[]
    for i in range(20,len(days)-2):
        a,b,c=days[i:i+3];x=feature_at(spot,days,i)
        if x is None or any(set(surf[d])!={'C','P'} for d in (a,b,c)):continue
        y=[math.log(spot[b]/spot[a]),math.log(spot[c]/spot[a])]
        for r in ('C','P'):y += [math.log(surf[b][r]/surf[a][r]),math.log(surf[c][r]/surf[a][r])]
        panel.append(dict(day=a,end=c,x=x,y=y))
    traces=[];records=[];preview=[]
    for t in baseline['traces']:
        d=t['signal'];i=days.index(d);a,b=days[i+1:i+3];paths,used=scenarios(panel,d,feature_at(spot,days,i));qs=[q for q in by[d] if eligible(q,b)]
        ranked=rank(qs,paths,(date.fromisoformat(a)-date.fromisoformat(d)).days,(date.fromisoformat(b)-date.fromisoformat(d)).days) if paths is not None else []
        sel=next((r for r in ranked if r['candidate']),None);r=actual(idx,sel['contract'] if sel else None,a,b);r['signal']=d;records.append(r)
        traces.append(dict(signal=d,eligible=len(qs),ranked=len(ranked),scenario_count=len(used),last_training_exit=max((u['end'] for u in used),default=None),selected=sel,spot_log_return_forecast=np.quantile(paths[:,1],[.05,.5,.95]).tolist() if paths is not None else None,iv_log_change_forecast={side:np.quantile(paths[:,j],[.05,.5,.95]).tolist() for side,j in [('call',3),('put',5)]} if paths is not None else None))
        if ranked:preview=ranked[:15]
    stress={}
    for slip in (.05,.10):
        rs=[]
        for r in records:
            i=days.index(r['signal']);a,b=days[i+1:i+3];rs.append(actual(idx,r.get('contract'),a,b,slip))
        stress[str(slip)]=agg(rs)
    scored=[(r,t['selected']) for r,t in zip(records,traces) if r.get('trade') and 'pnl' in r and t['selected']]
    cal=dict(n=len(scored),brier=float(np.mean([(s['pop']-(r['pnl']>0))**2 for r,s in scored])) if scored else None,mean_predicted_pop=float(np.mean([s['pop'] for r,s in scored])) if scored else None,observed_win_rate=float(np.mean([r['pnl']>0 for r,s in scored])) if scored else None,interval_90_coverage=float(np.mean([s['p05']<=r['net_return']<=s['p95'] for r,s in scored])) if scored else None)
    return dict(version='chain-v0.6',study='Exploratory full eligible short-dated chain scan; NOT independent validation',audit=audit,summary=agg(records),stress_frozen=stress,calibration=cal,frozen_baselines={k:baseline['policies'][k] for k in ('calls','puts','momentum','reversal','ridge_frozen','ridge_contract')},ranked_total=sum(t['ranked'] for t in traces),eligible_total=sum(t['eligible'] for t in traces),causality=all(t['last_training_exit'] is None or t['last_training_exit']<t['signal'] for t in traces),traces=traces,records=records,last_rank_preview=preview,live_authorized=False,limitations=['Daily quotes lack precise timestamps; fills unknown.','European zero-carry pricing with additive midpoint anchor approximates American options; dividends/rates/early exercise omitted.','ATM IV proxy shifts across strikes and maturities, not full surface dynamics.','Overlapping nearest-regime empirical scenarios; probabilities uncalibrated; small sample.','7–21 DTE, +/-10% log moneyness, valid IV, spread <=12%, ask >=$0.50; not all expirations.','Unresolved exits are not zero; no intraday or capital-normalized results.','Standard multiplier assumed. Previously inspected sample.'])
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('archive');p.add_argument('--baseline',default='contract_alpha_report.json');p.add_argument('--out',required=True);a=p.parse_args();r=run(a.archive,json.loads(Path(a.baseline).read_text()));Path(a.out).write_text(json.dumps(r,indent=2,allow_nan=False));print(json.dumps({k:r[k] for k in ('summary','stress_frozen','calibration','ranked_total','eligible_total','causality')},indent=2))
