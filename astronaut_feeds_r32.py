"""Local evidence checks only. Never authorizes a quote or order."""
from pathlib import Path
from contextlib import closing
import sqlite3, math, json, os
from datetime import datetime, timezone
SYMS=('SPY','QQQ','IWM','TSLA','NVDA','MU','CRWV')
def validate(rows,expected):
    seen=set()
    clean=[]
    for day,o,h,l,c,v in rows:
        if day not in expected:continue
        if day in seen or not all(math.isfinite(x) and x>0 for x in (o,h,l,c,v)) or not l<=min(o,c)<=max(o,c)<=h:
            raise ValueError('invalid or duplicate daily bar')
        seen.add(day)
        clean.append((day,o,h,l,c,v))
    if not clean:raise ValueError('no completed sessions')
    return clean

def history(root):
    import yfinance as yf
    import exchange_calendars as xc
    import pandas as pd
    now=pd.Timestamp.now(tz='UTC')
    cal=xc.get_calendar('XNYS')
    sessions=cal.sessions_in_range((now-pd.Timedelta(days=410)).date(),now.date())
    days=[str(x.date()) for x in sessions if cal.session_close(x)+pd.Timedelta(minutes=30)<now][-252:]
    out={}
    folder=Path(root)/'AstronautData'
    folder.mkdir(exist_ok=True)
    with closing(sqlite3.connect(folder/'history.sqlite',timeout=8)) as db:
        db.execute('create table if not exists daily(symbol,day,o,h,l,c,v,seen,source,primary key(symbol,day,seen))')
        for sym in SYMS:
            try:
                bars=yf.Ticker(sym).history(start=days[0],interval='1d',auto_adjust=False,actions=False,timeout=10)
                rows=validate(((str(i.date()),*[float(r[k]) for k in ('Open','High','Low','Close','Volume')]) for i,r in bars.iterrows()),set(days))
                stamp=datetime.now(timezone.utc).isoformat()
                with db:
                    for row in rows:
                        prev=db.execute('select o,h,l,c,v from daily where symbol=? and day=? order by seen desc limit 1',(sym,row[0])).fetchone()
                        if prev!=row[1:]:db.execute('insert into daily values(?,?,?,?,?,?,?,?,?)',(sym,*row,stamp,'yfinance'))
                out[sym]=dict(count=len(rows),last=max(r[0] for r in rows),missing=len(days)-len(rows))
            except Exception as e:out[sym]=dict(error=type(e).__name__)
    result=dict(expected_last=days[-1],symbols=out,checked=datetime.now(timezone.utc).isoformat(),source='yfinance daily, auto_adjust=False')
    tmp=folder/'history.tmp'
    tmp.write_text(json.dumps(result))
    os.replace(tmp,folder/'history.json')
    return result

def stock(folder,at):
    path=folder/'trades.sqlite'
    if not path.is_file():return {'status':'NO_TRADE_DATABASE'}
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=1)) as db:
        rows=db.execute('select symbol,provider_time,received_ns,push_type from trades order by rowid desc limit 2048').fetchall()
    out={}
    for sym,t,n,kind in rows:
        if sym in out:continue
        age=at.timestamp()-n/1e9
        out[sym]=dict(provider_time=t,receipt_age_s=round(age,2),recent_receipt=0<=age<=15,push_type=kind)
    return dict(status='RECEIPTS_ONLY' if out else 'NO_TRADES',latest_in_last_2048=out)

def report(root,at,books,news):
    folder=Path(root).resolve()/'AstronautData'
    result={'asof':at.isoformat(),'execution_authorized':False,'decision':'PASS'}
    def options():
        b=books()
        return dict(status=b.get('status'),requested=b.get('requested'),accepted=b.get('accepted'),rejected=b.get('rejected'),recent_callbacks=sum(r.get('recent_receipt') is True for r in b['rows']),exchange_authenticated=False)
    def headlines():
        n=news()
        return dict(status=n['status'],fresh_sources=[f['source'] for f in n['feeds'] if f.get('fresh')],other_sources=[f['source'] for f in n['feeds'] if not f.get('fresh')],recently_observed_items=len(n['rows']),latest_publication=max((r.get('published_at') or '' for r in n['rows']),default=None))
    def daily():
        data=json.loads((folder/'history.json').read_text())
        data['recent_check']=0<=(at-datetime.fromisoformat(data['checked'])).total_seconds()<7200
        return data
    for k,fn in [('stocks',lambda:stock(folder,at)),('options',options),('news',headlines),('history',daily)]:
        try:result[k]=fn()
        except FileNotFoundError:result[k]={'status':'WAITING_FOR_FIRST_CHECK'}
        except Exception as e:result[k]={'error':type(e).__name__}
    return result
