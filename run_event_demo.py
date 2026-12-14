"""Synthetic positive/negative controls. Run from repository root."""
import json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent/'tests'))
from test_event_forecast import fixture
from event_forecast import walk_forward,HORIZONS

def main():
    out={'data':'SYNTHETIC_ONLY','calibrated':False,'live_authorized':False,'results':{}}
    for signal in (True,False):
        a=fixture(150,signal=signal);runs=[]
        for h in HORIZONS:
            r=walk_forward(a,h,test_start=a[100]['decision_at']);r.pop('trace');runs.append(r)
        out['results']['injected_signal' if signal else 'null_control']=runs
    print(json.dumps(out,indent=2,allow_nan=False))
if __name__=='__main__':main()
