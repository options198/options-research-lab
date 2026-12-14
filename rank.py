"""Rank a separate point-in-time candidate file; never publish a live trade."""
import argparse,json
from engine import load,label,estimate,Config,VERSION

def main():
    p=argparse.ArgumentParser(); p.add_argument('history'); p.add_argument('candidates'); a=p.parse_args()
    history=load(a.history); candidates=load(a.candidates); c=Config()
    if not candidates or len({q.asof for q in candidates})!=1: raise ValueError('one decision timestamp required')
    if not history or history[0].source!=candidates[0].source: raise ValueError('source mismatch')
    hist,_=label(history,c)
    result=[{'contract':q.contract,**estimate(q,list(hist.values()),c)} for q in candidates]
    result.sort(key=lambda x:x.get('uncertainty_penalized_score',-1e9),reverse=True)
    print(json.dumps({'version':VERSION,'production_authorized':False,'mode':'RESEARCH_ONLY','asof':candidates[0].asof.isoformat(),'results':result},indent=2,allow_nan=False))
if __name__=='__main__': main()
