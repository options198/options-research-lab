import argparse, hashlib, io, json, zipfile, statistics, math
from collections import Counter
from pathlib import Path
import pandas as pd
import numpy as np
import exchange_calendars as xc
from historical import parse, replay
COLS='contract underlying expiration type strike style quote_date bid bid_size ask ask_size quote_time underlying_close settlement_time iv'.split()
def load(archive):
    accepted=[]; rejects=Counter(); counts=Counter(); quality=Counter()
    with zipfile.ZipFile(archive) as z:
        m=json.loads(z.read('day_by_date/manifest.json')); entries=m['files']; names=[e['name'] for e in entries]
        if len(names)!=len(set(names)): raise ValueError('duplicate filenames')
        actual={n for n in z.namelist() if n.startswith('day_by_date/') and n.endswith('_options.csv')}
        if actual!={'day_by_date/'+n for n in names}: raise ValueError('archive/manifest mismatch')
        sessions=[n[:10] for n in sorted(names)]
        expected=[x.strftime('%Y-%m-%d') for x in xc.get_calendar('XNYS').sessions_in_range(sessions[0],sessions[-1])]
        if sessions!=expected: raise ValueError('calendar mismatch')
        for e in sorted(entries,key=lambda e:e['name']):
            b=z.read('day_by_date/'+e['name']); day=e['name'][:10]
            if len(b)!=e['bytes'] or hashlib.sha256(b).hexdigest()!=e['sha256']: raise ValueError('checksum mismatch '+day)
            header=pd.read_csv(io.BytesIO(b),nrows=0).columns
            # V4 replaces quote_time with iv_surface. Never infer quote time from the date.
            required=[col for col in COLS if col!='quote_time']
            if not set(required).issubset(header): raise ValueError('unsupported archive columns '+day)
            df=pd.read_csv(io.BytesIO(b),usecols=[col for col in COLS if col in header],dtype=str,keep_default_na=False)
            if 'quote_time' not in df: df['quote_time']=''
            if len(df)!=e['rows'] or not df.quote_date.eq(day).all(): raise ValueError('row/date mismatch '+day)
            counts.update(df.underlying.value_counts().to_dict()); quality['blank_quote_time']+=int(df.quote_time.eq('').sum())
            if df.duplicated(['contract','quote_date']).any(): raise ValueError('duplicate contract/date '+day)
            spy=df[df.underlying.eq('SPY')]; dte=(pd.to_datetime(spy.expiration)-pd.Timestamp(day)).dt.days
            sub=spy[dte.between(0,21)]; quality['spy_rows_0_21dte']+=len(sub)
            for row in sub.to_dict('records'):
                try: q=parse(row,'historicaldata_eod')
                except (ValueError,KeyError,TypeError) as exc: rejects[str(exc)]+=1; continue
                accepted.append(q)
    if sum(counts.values())!=m['rows_total']: raise ValueError('manifest total mismatch')
    with open(archive,'rb') as f: sha=hashlib.file_digest(f,'sha256').hexdigest()
    return accepted,sessions,{'archive_sha256':sha,'verified_files':len(sessions),'row_total':sum(counts.values()),'rows_by_underlying':dict(counts),'calendar':'exchange_calendars XNYS '+xc.__version__,'sessions':len(sessions),'first':sessions[0],'last':sessions[-1],'quality':dict(quality),'accepted_spy_0_21dte':len(accepted),'rejected_spy_0_21dte':dict(rejects),'source':'HistoricalData.net uploaded sample; checksum against bundled manifest, not independent attestation'}
def summarize(records,seed=194):
    p=[r['pnl'] for r in records if 'pnl' in r]; v=[r['net_return'] for r in records if 'pnl' in r]; n=len(p)
    gw=sum(x for x in p if x>0); gl=-sum(x for x in p if x<0); cum=peak=dd=0
    for x in p: cum+=x; peak=max(peak,cum); dd=max(dd,peak-cum)
    ci=None
    if n>=10:
        a=np.array([r.get('net_return',np.nan) for r in records]); L=5; rng=np.random.default_rng(seed); means=[]
        for _ in range(2000):
            ix=(rng.integers(0,len(a),size=(math.ceil(len(a)/L),1))+np.arange(L)).ravel()[:len(a)]%len(a)
            if np.isfinite(a[ix]).any(): means.append(float(np.nanmean(a[ix])))
        ci=[float(x) for x in np.quantile(means,[.025,.975])]
    return {'signals':len(records),'status':dict(Counter(r['status'] for r in records)),'resolved':n,'pnl':round(sum(p),2),'mean_return':statistics.mean(v) if n else None,'win_rate':sum(x>0 for x in p)/n if n else None,'profit_factor':gw/gl if gl else None,'closed_drawdown':round(dd,2),'return_bootstrap_95pct':ci}
def run(archive):
    rows,sessions,audit=load(archive); out={'audit':audit,'study':'Frozen v0.2 SPY EOD baselines; exploratory; one contract; $0.65/side, varied slippage','results':{}}
    for slip in (0,.01,.05,.10):
        result=replay(rows,sessions,'SPY',slip=slip); res={}
        for name,st in result['strategies'].items():
            r=st['records']; res[name]={'all':summarize(r),'jul_sep':summarize([x for x in r if x['signal']<'2022-10-01' and x.get('exit_session',x['signal'])<'2022-10-01']),'oct_dec':summarize([x for x in r if x['signal']>='2022-10-01'])}
        out['results'][str(slip)]=res
    out['production_authorized']=False; out['limitations']=['Exact quote times and age absent; EOD quotes are not fills.','Standard 100-share multiplier assumed, not verified with OCC references.','Revised archival data, not as-of feed.','Bootstrap intervals descriptive, conditional on resolved quotes; no multiple testing correction.','Dollar P&L sums one contract per trade; not a funded account return.','Six months, one market; chronological splits exploratory, not independent holdout.','No intraday tests; no portfolio or intratrade drawdown model.']
    return out
if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('archive'); p.add_argument('--out',required=True); a=p.parse_args(); out=run(a.archive); Path(a.out).write_text(json.dumps(out,indent=2,allow_nan=False)); print(json.dumps(out['audit'],indent=2)); print(json.dumps(out['results']['0.01'],indent=2))
