"""Generate synthetic fixtures only; never use this for claims of profitability."""
from engine import Quote, ET
from dataclasses import asdict
from datetime import datetime,timedelta
import random,csv

def generate(path='synthetic.csv'):
    rng=random.Random(42); rows=[]; start=datetime(2024,1,2,11,30,tzinfo=ET)
    for i in range(150):
        t=start+timedelta(days=i)
        if t.weekday()>=5: continue
        expiry=t+timedelta(days=7,hours=6)
        for right in ('C','P'):
            for strike in (98.,100.,102.):
                sym=f'DEMO-{i}-{right}-{strike}'
                bid=2.+rng.uniform(-.10,.10); ask=bid+.12
                m=rng.uniform(.001,.008); rs=rng.uniform(-.002,.005)
                a=Quote(t,t,t,'DEMO',sym,right,expiry,100.,strike,bid,ask,5,5,.35,m,rs,.27,'up','synthetic')
                end=t+timedelta(hours=1); b=max(.01,bid*(1+rng.gauss(.30 if right=='C' else -.08,.20)))
                z=Quote(end,end,end,'DEMO',sym,right,expiry,100.2,strike,b,b+.12,5,5,.35,m,rs,.27,'up','synthetic')
                rows += [asdict(a),asdict(z)]
    with open(path,'w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
if __name__=='__main__': generate()
