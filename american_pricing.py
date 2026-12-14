"""CRR American exercise approximation with continuous carry, no discrete dividends."""
from math import exp, sqrt, isfinite
import numpy as np

def american_value(s,k,t,vol,rate,dividend,side,steps=200):
    if side not in ('C','P') or not all(isfinite(v) for v in (s,k,t,vol,rate,dividend)) or min(s,k,vol)<=0 or t<0 or not isinstance(steps,int) or isinstance(steps,bool) or not 2<=steps<=2048:
        raise ValueError('unsupported pricing inputs')
    sign=1 if side=='C' else -1
    if t==0: return max(0.,sign*(s-k))
    dt=t/steps; u=exp(vol*sqrt(dt)); d=1/u; p=(exp((rate-dividend)*dt)-d)/(u-d)
    if not 0<=p<=1: raise ValueError('invalid risk-neutral lattice probability')
    discount=exp(-rate*dt)
    j=np.arange(steps+1); prices=s*np.exp((2*j-steps)*vol*sqrt(dt))
    values=np.maximum(0.,sign*(prices-k))
    for n in range(steps-1,-1,-1):
        prices=prices[:-1]*u
        values=np.maximum(sign*(prices-k),discount*((1-p)*values[:-1]+p*values[1:]))
    return float(values[0])

def checked_american_value(s,k,t,vol,rate,dividend,side,steps=200):
    """Two-grid numerical check, not a proof of model accuracy."""
    a=american_value(s,k,t,vol,rate,dividend,side,steps)
    b=american_value(s,k,t,vol,rate,dividend,side,2*steps)
    if abs(a-b)>max(.05,.02*b): raise ValueError('lattice grid discrepancy')
    return b
