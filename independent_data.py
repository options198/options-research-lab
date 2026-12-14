"""Normalizer for documented Dubach preservation mirror parquet schema.
Not exercised on vendor bytes. Require raw unadjusted spot input and explicit calendar.
"""
import argparse,hashlib,json
from pathlib import Path
from dataclasses import replace
from collections import Counter
import pandas as pd
from historical import parse,replay

def normalize(chains, underlying, symbol, sessions, spot_column='close'):
    required=set('contract_id symbol expiration strike type bid bid_size ask ask_size date implied_volatility'.split())
    if not required<=set(chains): raise ValueError('missing chain fields: '+str(sorted(required-set(chains))))
    if not {'date',spot_column}<=set(underlying): raise ValueError('explicit raw close column required')
    if not sessions or sessions!=sorted(set(sessions)): raise ValueError('invalid calendar')
    spots=underlying.copy();spots['date']=pd.to_datetime(spots.date).dt.strftime('%Y-%m-%d')
    if spots.date.duplicated().any(): raise ValueError('duplicate spot dates')
    spot=spots.set_index('date')[spot_column].to_dict()
    if not set(sessions)<=set(spot): raise ValueError('missing underlying sessions')
    chains=chains[chains.symbol.eq(symbol)].copy();chains['date']=pd.to_datetime(chains.date).dt.strftime('%Y-%m-%d'); chains['expiration']=pd.to_datetime(chains.expiration).dt.strftime('%Y-%m-%d')
    chains=chains[chains.date.isin(sessions)]
    if chains.duplicated(['date','contract_id']).any(): raise ValueError('duplicate chain key')
    rows=[]; rejects=Counter()
    for r in chains.to_dict('records'):
        day=r['date']; exp=r['expiration']; right=str(r['type']).lower();right={'c':'call','p':'put'}.get(right,right)
        # Only standard-root American-style ETF contract candidates; deliverable independently unverified.
        q=dict(underlying=symbol,contract=str(r['contract_id']),quote_date=day,expiration=exp,type=right,style='A',settlement_time='PM',strike=r['strike'],underlying_close=spot[day],bid=r['bid'],ask=r['ask'],bid_size=r['bid_size'],ask_size=r['ask_size'],iv=r['implied_volatility'] if pd.notna(r['implied_volatility']) else '')
        try: rows.append(replace(parse(q,'historicaldata_eod'),source='dubach_mirror_eod'))
        except (ValueError,KeyError,TypeError,OverflowError) as e: rejects[str(e)]+=1
    if not rows or not set(sessions)<={q.day for q in rows}: raise ValueError('missing accepted chain sessions')
    return rows,dict(source='Dubach preservation mirror (unverified vendor provenance)',accepted=len(rows),rejected=dict(rejects),sessions=len(sessions),rights_review='pending',deliverables_verified=False,quote_age_verified=False)

def sha(p):
    with open(p,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--chains',required=True,nargs='+');p.add_argument('--underlying',required=True);p.add_argument('--calendar',required=True);p.add_argument('--spot-column',required=True,help='must be verified unadjusted close');p.add_argument('--symbol',default='SPY');p.add_argument('--out',required=True);a=p.parse_args()
    data=pd.concat([pd.read_parquet(f) for f in a.chains],ignore_index=True); sessions=Path(a.calendar).read_text().splitlines(); rows,audit=normalize(data,pd.read_parquet(a.underlying),a.symbol,sessions,a.spot_column); result=replay(rows,sessions,a.symbol);result['audit']=dict(audit,hashes={f:sha(f) for f in [*a.chains,a.underlying,a.calendar]});Path(a.out).write_text(json.dumps(result,indent=2,allow_nan=False))
