"""Research-only catalyst-to-contract scenario engine; never authorizes orders."""
from datetime import datetime
from math import exp, log, sqrt, erf, isfinite


def utc(value):
    t = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if t.utcoffset() is None:
        raise ValueError('timezone required')
    return t


def num(x, lo, hi):
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not isfinite(x) or not lo <= x <= hi:
        raise ValueError('numeric input outside research bounds')
    return float(x)


def known(record, at):
    published, captured = utc(record['published_at']), utc(record['captured_at'])
    if not published <= captured <= at or not record.get('source_id') or not record.get('fingerprint'):
        raise ValueError('missing provenance or future evidence')


def cdf(x):
    return (1 + erf(x / sqrt(2))) / 2


def option_value(s, k, t, vol, rate, dividend, side):
    intrinsic = max(0, s-k if side == 'C' else k-s)
    if t <= 0:
        return intrinsic
    d1 = (log(s/k)+(rate-dividend+vol*vol/2)*t)/(vol*sqrt(t))
    d2 = d1-vol*sqrt(t)
    call = s*exp(-dividend*t)*cdf(d1)-k*exp(-rate*t)*cdf(d2)
    put = k*exp(-rate*t)*cdf(-d2)-s*exp(-dividend*t)*cdf(-d1)
    # European approximation with intrinsic floor, not American exercise model.
    return max(intrinsic, call if side == 'C' else put)


def analyze(event, market, scenarios, contracts, *, horizon_days=2, max_age_seconds=60,
            fee=.65, slip=.02, stress_slip=.10):
    """Input scenarios are assumptions, not estimated probabilities. All quotes per share."""
    at = utc(market['decision_at'])
    known(event, at); known(market, at)
    if event.get('issuer') != market.get('symbol') or not event.get('thesis'):
        raise ValueError('issuer mismatch or missing thesis')
    if event.get('public') is not True or event.get('rights_cleared') is not True:
        raise ValueError('public lawful evidence required')
    horizon_days = num(horizon_days, .01, 30)
    max_age_seconds = num(max_age_seconds, 1, 300)
    fee = num(fee, 0, 100); slip = num(slip, 0, 10); stress_slip = num(stress_slip, slip, 10)
    if not 0 <= (at-utc(market['quote_at'])).total_seconds() <= max_age_seconds:
        raise ValueError('stale or future underlying quote')
    if utc(market['quote_at']) > utc(market['captured_at']):
        raise ValueError('underlying quote after capture')
    s = num(market['spot'], .01, 1e6); before = num(event['spot_before'], .01, 1e6)
    old_eps = num(event['old_eps'], .01, 1e5)
    rate = num(market['rate'], -.1, .3); dividend = num(market['dividend_yield'], 0, .3)
    if len(scenarios) < 3 or len(scenarios) > 100:
        raise ValueError('at least three scenarios required')
    paths = []
    for sc in scenarios:
        w = num(sc['weight'], 0, 1); eps = num(sc['forward_eps'], .01, 1e5)
        multiple = num(sc['multiple'], 1, 100); fraction = num(sc['convergence'], 0, 1)
        iv_shift = num(sc['iv_shift'], -1, 1)
        fair = eps*multiple; future = s + fraction*(fair-s)
        # Bounds avoid treating giant extrapolations as signals.
        num(future/s-1, -.5, .5)
        paths.append(dict(name=sc['name'], weight=w, fair_value=fair, future_spot=future,
                          eps_revision=eps/old_eps-1, iv_shift=iv_shift))
    if abs(sum(p['weight'] for p in paths)-1)>1e-8 or not any(p['future_spot']<s and p['weight']>0 for p in paths) or not any(p['future_spot']>s and p['weight']>0 for p in paths):
        raise ValueError('weights must sum to one; two-sided positive-weight risk required')
    results=[]; rejected=[]; seen=set()
    for q in contracts:
        try:
            cid=q['id']
            if not isinstance(cid,str) or not cid or cid in seen: raise ValueError('duplicate or missing contract ID')
            seen.add(cid)
            known(q,at)
            if q.get('symbol')!=market['symbol'] or q.get('side') not in ('C','P') or q.get('multiplier')!=100 or q.get('standard_deliverable') is not True:
                raise ValueError('unsupported contract')
            if q.get('iv_valid') is not True or q.get('quote_verified') is not True or q.get('rights_cleared') is not True:
                raise ValueError('unverified quote, IV or rights')
            qt=utc(q['quote_at'])
            if not 0 <= (at-qt).total_seconds() <= max_age_seconds or qt>utc(q['captured_at']): raise ValueError('stale/future option quote')
            dte=(utc(q['expires_at'])-at).total_seconds()/86400
            num(dte, horizon_days, 60)
            k=num(q['strike'],.01,1e6); bid=num(q['bid'],.01,1e5); ask=num(q['ask'],.5,1e5)
            iv=num(q['iv'],.03,3); num(q['bid_size'],1,1e9); num(q['ask_size'],1,1e9)
            if bid>ask or (ask-bid)/((ask+bid)/2)>.12 or abs(log(k/s))>.15: raise ValueError('liquidity/moneyness filter')
            mid=(ask+bid)/2; anchor=mid-option_value(s,k,dte/365,iv,rate,dividend,q['side'])
            if abs(anchor)>max(.25,.25*mid): raise ValueError('large model-to-market pricing discrepancy')
            def pnl(path, cost_slip):
                future=path['future_spot']; v=max(.03,min(3,iv+path['iv_shift'])); t=(dte-horizon_days)/365
                intrinsic=max(0,future-k if q['side']=='C' else k-future)
                mark=option_value(future,k,t,v,rate,dividend,q['side'])
                mark=max(intrinsic,mark+anchor) if t>0 else intrinsic
                entry=(ask+cost_slip)*100+fee
                exit=max(0,(mark-(ask-bid)/2-cost_slip)*100-fee)
                return exit-entry,entry
            vals=[pnl(p,slip) for p in paths]; returns=[x/e for x,e in vals]; w=[p['weight'] for p in paths]
            ev=sum(a*x for a,(x,e) in zip(w,vals)); ret=sum(a*x for a,x in zip(w,returns)); pop=sum(a for a,(x,e) in zip(w,vals) if x>0)
            stress=sum(p['weight']*pnl(p,stress_slip)[0] for p in paths)
            worst=min(returns)
            results.append(dict(id=cid,side=q['side'],strike=k,days_to_expiry=dte,entry_cost=vals[0][1],scenario_ev=ev,scenario_return=ret,scenario_positive_weight=pop,worst_scenario_return=worst,stress_ev=stress,scenario_pnl=[dict(name=p['name'],pnl=x) for p,(x,e) in zip(paths,vals)],research_filter=ev>0 and stress>0 and pop>=.55 and worst>=-.65 and ret<=1))
        except (ValueError,KeyError,TypeError,OverflowError,AttributeError) as exc:
            rejected.append(dict(id=q.get('id') if isinstance(q,dict) else None,reason=str(exc)))
    results.sort(key=lambda r:(-r['scenario_return'],r['id']))
    candidates=[r['id'] for r in results if r['research_filter']]
    return dict(symbol=market['symbol'], thesis=event['thesis'], stock_reaction=s/before-1, paths=paths,
                expected_spot_assumption=sum(p['weight']*p['future_spot'] for p in paths),ranked=results,rejected=rejected,
                research_candidates=candidates,decision='PASS',live_authorized=False,calibrated=False,
                limitations=['Subjective scenarios, not forecast probabilities','European pricing approximation with market anchor; early exercise and discrete dividends omitted','Exit spread held fixed; fills not verified','Independent validation required'])
