"""Research-only coherence gate; no authority to publish or trade.
Post-pilot design: a direction conflict is a reason to abstain, not to flip.
Moneyness is rechecked using an entry-time observation, never an exit price.
Tolerance defaults are illustrative and must be frozen before fresh evaluation.
"""
import math

def check(direction, p_up, p_down, strike, entry_spot, arm, *, atm_tolerance=.01, wing_min=.01, wing_max=.03):
    if direction not in ('call','put') or arm not in ('ITM','ATM','OTM'):
        raise ValueError('invalid direction or arm')
    values=(p_up,p_down,strike,entry_spot,atm_tolerance,wing_min,wing_max)
    if not all(math.isfinite(v) for v in values) or min(p_up,p_down)<0 or p_up+p_down>1+1e-12 or min(strike,entry_spot)<=0 or not 0<atm_tolerance<=wing_min<wing_max:
        raise ValueError('invalid input')
    m=(1 if direction=='call' else -1)*math.log(strike/entry_spot)
    p=p_up if direction=='call' else p_down
    reasons=[]
    if p<=.5: reasons.append('direction_probability_conflict')
    if not {'ITM':-wing_max<=m<=-wing_min,'ATM':abs(m)<=atm_tolerance,'OTM':wing_min<=m<=wing_max}[arm]: reasons.append('entry_moneyness_drift')
    return dict(status='PASS' if reasons else 'RESEARCH_ONLY',reasons=reasons,directional_log_moneyness=m,p_direction=p,live_authorized=False,promotion_authorized=False)
