"""Execute ADAPTIVE_EOD_R1 on local sample; development only, no quote fills."""
import argparse, hashlib, io, json, zipfile
from pathlib import Path
import numpy as np
import pandas as pd
import exchange_calendars as xc

def load(path):
    dates=[]; spots=[]; total=0
    with zipfile.ZipFile(path) as z:
        m=json.loads(z.read('day_by_date/manifest.json'))
        for f in m['files']:
            b=z.read('day_by_date/'+f['name'])
            if len(b)!=f['bytes'] or hashlib.sha256(b).hexdigest()!=f['sha256']: raise ValueError('manifest mismatch')
            d=pd.read_csv(io.BytesIO(b),usecols=['underlying','quote_date','underlying_close'])
            if len(d)!=f['rows']: raise ValueError('row count')
            total+=len(d); s=d[d.underlying=='SPY']; day=f['name'][:10]
            p=s.underlying_close.dropna().unique()
            if len(p)!=1 or not np.isfinite(p[0]) or p[0]<=0 or not s.quote_date.eq(day).all(): raise ValueError('spot/date mismatch')
            dates.append(day); spots.append(float(p[0]))
        if total!=m['rows_total']:raise ValueError('total mismatch')
    expected=[s.date().isoformat() for s in xc.get_calendar('XNYS').sessions_in_range('2022-07-01','2022-12-30')]
    if dates!=expected:raise ValueError('calendar mismatch')
    return dates,np.log(spots),total

def features(logs,i):
    if i<30:return None
    r=np.diff(logs[i-30:i+1]); base=np.sqrt(np.mean(r[:20]**2)); recent=np.sqrt(np.mean(r[20:]**2))
    if base<=0:return None
    ratio=recent/base
    return int(np.sign(logs[i]-logs[i-5])), 'LOW' if ratio<.8 else 'HIGH' if ratio>=1.25 else 'NORMAL'

def scores(y,w,a):
    w=np.asarray(w,float);w/=w.sum(); y=np.asarray(y,float)
    p=float(w@(y>0)); order=np.argsort(y); sy=y[order]; cum=np.cumsum(w[order]); q=[float(sy[min(np.searchsorted(cum,k),len(sy)-1)]) for k in (.1,.9)]
    return dict(brier=float((p-(a>0))**2),crps=float(w@abs(y-a)-.5*(w@abs(y[:,None]-y[None,:])@w)),coverage=float(q[0]<=a<=q[1]),rms_mae=float(abs(np.sqrt(w@(y*y))-abs(a))),direction_correct=float((p>.5)==(a>0)) if p!=.5 else .5,p_up=p,n=len(y),ess=float(1/(w@w)))

def run(dates,logs):
    trace=[]
    for i,d in enumerate(dates):
        if not '2022-09-01'<=d<='2022-12-28' or i+2>=len(logs):continue
        q=features(logs,i); rec={'signal':d,'scores':{},'pass':{}}
        if q is None:rec['pass']={k:'warmup' for k in 'ABC'};trace.append(rec);continue
        j=np.array([j for j in range(30,i-2) if features(logs,j) is not None],int)
        f=[features(logs,k) for k in j]; a=float(logs[i+2]-logs[i+1]); y=logs[j+2]-logs[j+1]; same=np.array([x[0]==q[0] for x in f],bool); vol=np.array([x[1]==q[1] for x in f],bool)
        weights=2.**(-(i-j)/20)*np.where(same,2.,1.)*np.where(vol,2.,1.)
        for name,ys,w in [('A',y,np.ones(len(y))),('B',y[same],np.ones(sum(same))),('C',y,weights)]:
            if len(ys)<30:rec['pass'][name]='insufficient_mature_labels'
            else:rec['scores'][name]=scores(ys,w,a)
        trace.append(rec)
    common=[r for r in trace if len(r['scores'])==3]; keys=('brier','crps','coverage','rms_mae','direction_correct','ess')
    return dict(planned=len(trace),common=len(common),scored={k:sum(k in r['scores'] for r in trace) for k in 'ABC'},metrics={k:{m:float(np.mean([r['scores'][k][m] for r in common])) for m in keys} for k in 'ABC'} if common else {},trace=trace,independent_holdout=False,promotion_authorized=False,interpretation='30 mature observations per arm, all arms use common feature-eligible history; inverse empirical CDF quantiles; ties half credit; no options P&L; unadjusted closes; EOD availability assumed; previously examined development data')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('archive');p.add_argument('out');a=p.parse_args();d,l,n=load(a.archive);r=run(d,l);r['verified_rows']=n;r['sessions']=len(d);r['source']='HistoricalData.net';Path(a.out).write_text(json.dumps(r,indent=2,allow_nan=False));print(json.dumps({k:v for k,v in r.items() if k!='trace'},indent=2))
