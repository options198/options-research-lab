"""Daily chain normalization and precommitted close-to-close baselines. Research only."""
import argparse,csv,hashlib,json,math,re,statistics,zipfile,io
from collections import defaultdict,Counter
from dataclasses import dataclass,asdict
from datetime import date,datetime
from pathlib import Path

@dataclass(frozen=True)
class DailyQuote:
    day: str; symbol: str; contract: str; expiry: str; right: str
    strike: float; spot: float; bid: float; ask: float; bid_size: int; ask_size: int
    iv: float|None; source: str
    @property
    def dte(self): return (date.fromisoformat(self.expiry)-date.fromisoformat(self.day)).days
    @property
    def spread(self): return 2*(self.ask-self.bid)/(self.ask+self.bid)

def number(x):
    y=float(x)
    if not math.isfinite(y): raise ValueError('nonfinite')
    return y

def parse(r,source):
    if source not in ('historicaldata_eod','synthetic_eod'): raise ValueError('unknown source')
    s=r['underlying']; c=r['contract'].replace(' ',''); day=date.fromisoformat(r['quote_date']); exp=date.fromisoformat(r['expiration']); right={'call':'C','put':'P'}[r['type'].lower()]
    # Strict standard-root OCC format; exclude index options and nonstandard roots.
    if s not in ('SPY','QQQ','TSLA','NVDA','AMD','MU','SMH','META','AMZN','AAPL','KO') or r['style']!='A' or r['settlement_time']!='PM': raise ValueError('unsupported deliverable/style')
    if not re.fullmatch(re.escape(s)+r'\d{6}[CP]\d{8}',c): raise ValueError('nonstandard root')
    strike,spot,bid,ask=map(number,(r['strike'],r['underlying_close'],r['bid'],r['ask']))
    if c!=f'{s}{exp:%y%m%d}{right}{round(strike*1000):08d}': raise ValueError('contract identity mismatch')
    bs,az=int(r['bid_size']),int(r['ask_size']); iv=number(r['iv']) if r.get('iv') else None
    if not (exp>=day and strike>0 and spot>0 and 0<=bid<=ask and ask>0 and bs>=0 and az>=0): raise ValueError('invalid quote')
    if iv is not None and iv<=0: iv=None
    return DailyQuote(str(day),s,c,str(exp),right,strike,spot,bid,ask,bs,az,iv,source)

def ingest(path,source,symbols):
    rows={}; rejected=Counter(); counts=Counter(); seen=set()
    def read(f):
        reader=csv.DictReader(f)
        required={'underlying','contract','quote_date','expiration','type','style','settlement_time','strike','underlying_close','bid','ask','bid_size','ask_size'}
        if not required.issubset(reader.fieldnames or []): raise ValueError('missing vendor schema fields')
        for r in reader:
            if r['underlying'] not in symbols: continue
            counts['input_target_rows']+=1
            try: q=parse(r,source)
            except (ValueError,KeyError,TypeError) as e: rejected[str(e)]+=1; continue
            key=(q.day,q.contract)
            if key in seen: raise ValueError(f'duplicate key {key}')
            seen.add(key); rows[key]=q
    p=Path(path)
    if p.suffix.lower()=='.zip':
        with zipfile.ZipFile(p) as z:
            names=sorted(n for n in z.namelist() if re.search(r'\d{4}-\d{2}-\d{2}_options\.csv$',n))
            if not names: raise ValueError('no matching daily option files')
            for n in names:
                with z.open(n) as raw,io.TextIOWrapper(raw,encoding='utf-8-sig',newline='') as f: read(f)
    else:
        with p.open(encoding='utf-8-sig',newline='') as f: read(f)
    if not rows: raise ValueError('no accepted rows')
    with p.open('rb') as f: digest=hashlib.file_digest(f,'sha256').hexdigest()
    return list(rows.values()),{'source':source,'input_sha256':digest,'input_target_rows':counts['input_target_rows'],'accepted':len(rows),'rejected':dict(rejected),'sessions':len({q.day for q in rows.values()}),'symbols':sorted({q.symbol for q in rows.values()}),'quote_resolution':'EOD; precise quote age and availability unknown','production_authorized':False}

def replay(rows,sessions,symbol,fee=.65,slip=.01):
    if len({q.source for q in rows})!=1: raise ValueError('mixed source')
    if sessions!=sorted(set(sessions)): raise ValueError('sessions must be unique and sorted')
    for d in sessions: date.fromisoformat(d)
    byday=defaultdict(list); idx={}; spot={}
    for q in rows:
        if q.symbol!=symbol: continue
        if q.day not in sessions: raise ValueError('quote outside calendar')
        if q.day in spot and abs(spot[q.day]-q.spot)>1e-6: raise ValueError('inconsistent spot')
        spot[q.day]=q.spot; byday[q.day].append(q); idx[q.day,q.contract]=q
    # select using signal-day quotes, buy next session close, sell following close.
    # no overlapping positions within strategy; test all strategies independently.
    policies=('always_call','always_put','five_day_momentum','five_day_reversal')
    result={}
    for policy in policies:
        rec=[]
        for i in range(5,len(sessions)-2,2):
            d,a,b=sessions[i:i+3]; prev=sessions[i-5]
            if d not in spot or prev not in spot:
                rec.append({'signal':d,'status':'MISSING_SIGNAL_DATA'}); continue
            mom=math.log(spot[d]/spot[prev]); direction='C' if mom>0 else 'P'
            right={'always_call':'C','always_put':'P','five_day_momentum':direction,'five_day_reversal':'P' if direction=='C' else 'C'}[policy]
            candidates=[q for q in byday[d] if q.right==right and 7<=q.dte<=21 and q.bid>0 and q.bid_size>=1 and q.ask_size>=1 and q.spread<=.12 and q.expiry>b]
            if not candidates: rec.append({'signal':d,'status':'PASS_NO_CONTRACT'}); continue
            q=min(candidates,key=lambda q:(abs(math.log(q.strike/q.spot)),abs(q.dte-14),q.spread,q.contract))
            entry=idx.get((a,q.contract)); exit=idx.get((b,q.contract)); r={'signal':d,'entry_session':a,'exit_session':b,'contract':q.contract,'momentum':mom}
            if entry is None or entry.ask_size<1 or entry.bid<=0 or entry.spread>.12:
                r['status']='UNRESOLVED_ENTRY'; rec.append(r); continue
            if exit is None or (exit.bid>0 and exit.bid_size<1):
                r['status']='UNRESOLVED_EXIT'; rec.append(r); continue
            cost=(entry.ask+slip)*100+fee; proceeds=max(0,exit.bid-slip)*100-fee if exit.bid else 0.
            r.update(status='ZERO_BID_MARK' if exit.bid==0 else 'QUOTE_PROXY',pnl=proceeds-cost,net_return=(proceeds-cost)/cost); rec.append(r)
        pnls=[r['pnl'] for r in rec if 'pnl' in r]; returns=[r['net_return'] for r in rec if 'pnl' in r]; cum=peak=dd=0.
        for p in pnls: cum+=p; peak=max(peak,cum); dd=max(dd,peak-cum)
        result[policy]={'counts':dict(Counter(r['status'] for r in rec)),'resolved':len(pnls),'net_pnl_one_contract':round(sum(pnls),2),'mean_net_return':statistics.mean(returns) if returns else None,'win_rate':sum(x>0 for x in pnls)/len(pnls) if pnls else None,'max_closed_trade_drawdown':round(dd,2),'records':rec,'promotion_blocked':True}
    return {'mode':'SYNTHETIC_SOFTWARE_TEST' if rows[0].source=='synthetic_eod' else 'EOD_EXPLORATORY_RESEARCH','symbol':symbol,'sessions':len(sessions),'missing_symbol_sessions':[d for d in sessions if d not in spot],'fee_per_side':fee,'slippage_per_share':slip,'strategies':result,'production_authorized':False,'warning':'EOD snapshot proxy, not executable fill evidence; close orders precommitted using prior session, exact quote age and point-in-time vendor publication unverified. Calendar supplied externally. Standard deliverables must be independently verified. No capital or intratrade drawdown model, no untouched test or proof of edge.'}

def main():
    p=argparse.ArgumentParser(); p.add_argument('input'); p.add_argument('--source',required=True,choices=['historicaldata_eod','synthetic_eod']); p.add_argument('--symbol',default='SPY'); p.add_argument('--calendar',required=True,help='one ISO trading date per line, independently sourced'); p.add_argument('--out',required=True); a=p.parse_args()
    rows,audit=ingest(a.input,a.source,{a.symbol}); sessions=Path(a.calendar).read_text().splitlines(); report=replay(rows,sessions,a.symbol); report['audit']=audit; report['calendar_sha256']=hashlib.sha256(Path(a.calendar).read_bytes()).hexdigest(); Path(a.out).write_text(json.dumps(report,indent=2,allow_nan=False)); print(json.dumps({**audit,'baseline_counts':{k:v['counts'] for k,v in report['strategies'].items()}},indent=2))
if __name__=='__main__': main()
