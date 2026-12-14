"""Causal, event-conditioned empirical return/IV distributions. Research only."""
from datetime import datetime, timedelta, timezone
from math import isfinite, sqrt
from statistics import median

FEATURES = ('reaction', 'relative_strength', 'realized_vol', 'eps_surprise', 'guidance_revision')
PRICE_ONLY = FEATURES[:3]
HORIZONS = (60, 1440, 2880)  # elapsed UTC minutes, not exchange sessions


def stamp(x):
    t = datetime.fromisoformat(x.replace('Z', '+00:00'))
    if t.utcoffset() is None: raise ValueError('timezone required')
    return t.astimezone(timezone.utc)


def number(x):
    if isinstance(x, bool) or not isinstance(x, (int,float)) or not isfinite(x):
        raise ValueError('finite numeric value required')
    return float(x)


def event(r):
    for k in ('id','issuer','kind','source_id','fingerprint'):
        if not isinstance(r.get(k),str) or not r[k].strip(): raise ValueError('missing '+k)
    if r.get('rights_cleared') is not True or r.get('public') is not True: raise ValueError('source gate')
    pub, cap, at = (stamp(r[k]) for k in ('published_at','captured_at','decision_at'))
    if not pub <= cap <= at: raise ValueError('event chronology')
    f = r['features']
    if set(f) != set(FEATURES): raise ValueError('feature schema')
    vals = {}
    for k in FEATURES:
        v = f[k]
        if not v.get('source_id') or not v.get('fingerprint') or not stamp(v['asof']) <= stamp(v['available_at']) <= at:
            raise ValueError('feature provenance or timing: '+k)
        vals[k] = number(v['value'])
    if vals['realized_vol'] <= 0 or vals['reaction'] <= -1: raise ValueError('invalid price features')
    return at, vals


def outcome(row, h, decision, clock=None):
    x = row['outcomes'][str(h)]
    basis = clock.basis if clock else 'elapsed_utc'
    if row.get('horizon_basis','elapsed_utc') != basis or x.get('horizon_basis','elapsed_utc') != basis: raise ValueError('horizon basis mismatch')
    target = clock.end(decision,h) if clock else decision + timedelta(minutes=h)
    observed, available = stamp(x['observed_at']), stamp(x['available_at'])
    if observed != target or available < observed: raise ValueError('label timing')
    if not x.get('source_id') or not x.get('fingerprint') or x.get('verified') is not True: raise ValueError('label provenance')
    ret, iv = number(x['log_return']), number(x['iv_change'])
    if abs(ret)>1 or abs(iv)>1: raise ValueError('outcome outside research bounds; audit required')
    return observed, available, ret, iv


def quantile(xs,p):
    a=sorted(xs); i=(len(a)-1)*p; j=int(i)
    return a[j]+(a[min(j+1,len(a)-1)]-a[j])*(i-j)


def forecast(rows, query, h, *, mode='catalyst', min_days=30, neighbors=40, embargo_minutes=1440, max_distance=4., clock=None):
    """One analog per UTC event day; only labels available strictly before embargo cutoff."""
    if h not in (clock.horizons if clock else HORIZONS) or mode not in ('catalyst','price_only','unconditional'): raise ValueError('unsupported configuration')
    if not (isinstance(min_days,int) and isinstance(neighbors,int) and 3<=min_days<=neighbors<=100 and embargo_minutes>=0 and max_distance>0): raise ValueError('invalid configuration')
    at,q=event(query)
    basis=clock.basis if clock else 'elapsed_utc'
    if query.get('horizon_basis','elapsed_utc')!=basis: raise ValueError('query horizon basis mismatch')
    if clock: clock.end(at,h)
    cutoff=at-timedelta(minutes=embargo_minutes)
    keys=FEATURES if mode=='catalyst' else PRICE_ONLY if mode=='price_only' else ()
    pool=[]; audit={'future_or_embargo':0,'different_kind':0,'invalid':0,'same_event':0}; ids=set(); fingerprints=set()
    for row in rows:
        try:
            d=stamp(row['decision_at'])
            if d>=cutoff: audit['future_or_embargo']+=1;continue
            if row['id']==query['id']: audit['same_event']+=1;continue
            if row['kind']!=query['kind']: audit['different_kind']+=1;continue
            if row.get('horizon_basis','elapsed_utc')!=basis: raise ValueError('training horizon basis mismatch')
            if (clock.end(d,h) if clock else d+timedelta(minutes=h))>=cutoff: audit['future_or_embargo']+=1;continue
            # Do not inspect an unavailable outcome's numerical contents.
            if stamp(row['outcomes'][str(h)]['available_at'])>=cutoff: audit['future_or_embargo']+=1;continue
            d,f=event(row)
            if row['id'] in ids: raise ValueError('duplicate event ID')
            ids.add(row['id'])
            key=(row['issuer'],row['fingerprint'])
            if key==(query['issuer'],query['fingerprint']): audit['same_event']+=1;continue
            if key in fingerprints: raise ValueError('duplicate event fingerprint')
            fingerprints.add(key)
            obs,avail,ret,iv=outcome(row,h,d,clock)
            if avail>=cutoff: audit['future_or_embargo']+=1;continue
            pool.append((d,row['id'],f,ret,iv,avail))
        except (KeyError,TypeError,ValueError,AttributeError,OverflowError): audit['invalid']+=1
    # Ambiguous duplicate or corrupt eligible data is a visible failure, not silent deletion.
    base=dict(event_id=query['id'],symbol=query['issuer'],decision_at=at.isoformat(),horizon_minutes=h,mode=mode,audit=audit,calibrated=False,live_authorized=False)
    if clock: base['horizon_basis']=basis; base['target_at']=clock.end(at,h).isoformat()
    if audit['invalid']: return dict(base,status='PASS',reason='invalid_training_records')
    if len({a[0].date() for a in pool})<min_days: return dict(base,status='PASS',reason='insufficient_mature_days')
    centers={k:median([a[2][k] for a in pool]) for k in keys}
    scale={k:max(1e-6,median([abs(a[2][k]-centers[k]) for a in pool])*1.4826) for k in keys}
    def distance(a): return sqrt(sum(((a[2][k]-q[k])/scale[k])**2 for k in keys)/max(1,len(keys)))
    chosen=[]; days=set()
    for a in sorted(pool,key=lambda a:(distance(a),-a[0].timestamp(),a[1])):
        if a[0].date() in days: continue
        if distance(a)>max_distance: continue
        chosen.append(a);days.add(a[0].date())
        if len(chosen)>=neighbors: break
    if len(chosen)<min_days:return dict(base,status='PASS',reason='out_of_support',matched_days=len(chosen))
    ret=[a[3] for a in chosen]; iv=[a[4] for a in chosen]; n=len(ret)
    return dict(base,status='RESEARCH_DISTRIBUTION',matched_days=n,latest_label_available=max(a[5] for a in chosen).isoformat(),
        mean_log_return=sum(ret)/n, up_weight=sum(x>0 for x in ret)/n,
        log_return_quantiles={str(p):quantile(ret,p) for p in (.1,.5,.9)},
        iv_change_quantiles={str(p):quantile(iv,p) for p in (.1,.5,.9)},
        paths=[dict(event_id=a[1],log_return=a[3],iv_change=a[4],weight=1/n) for a in chosen])


def crps(xs, y):
    # Equal-weight empirical continuous ranked probability score.
    n=len(xs)
    return sum(abs(x-y) for x in xs)/n - sum(abs(x-z) for x in xs for z in xs)/(2*n*n)

def walk_forward(rows, h, *, test_start, **kwargs):
    """Common-opportunity diagnostic, no tuning; retain PASS and missing outcomes."""
    start=stamp(test_start); trace=[]
    for q in sorted(rows,key=lambda r:stamp(r['decision_at'])):
        at=stamp(q['decision_at'])
        if at<start:continue
        reports={m:forecast(rows,q,h,mode=m,**kwargs) for m in ('unconditional','price_only','catalyst')}
        try: y=outcome(q,h,at,kwargs.get('clock'))[2]
        except (ValueError,KeyError,TypeError,AttributeError): y=None
        record=dict(id=q['id'],decision_at=q['decision_at'],actual_log_return=y,status={m:r['status'] for m,r in reports.items()})
        if y is not None and all(r['status']=='RESEARCH_DISTRIBUTION' for r in reports.values()):
            record['scores']={m:dict(brier=(r['up_weight']-(y>0))**2,mae=abs(r['mean_log_return']-y),coverage=float(r['log_return_quantiles']['0.1']<=y<=r['log_return_quantiles']['0.9']),crps=crps([p['log_return'] for p in r['paths']],y)) for m,r in reports.items()}
        trace.append(record)
    common=[r for r in trace if 'scores' in r]; metrics={m:{k:sum(r['scores'][m][k] for r in common)/len(common) for k in ('brier','mae','coverage','crps')} for m in ('unconditional','price_only','catalyst')} if common else {}
    return dict(horizon_minutes=h,opportunities=len(trace),common=len(common),missing_outcomes=sum(r['actual_log_return'] is None for r in trace),distribution_counts={m:sum(r['status'][m]=='RESEARCH_DISTRIBUTION' for r in trace) for m in ('unconditional','price_only','catalyst')},metrics=metrics,trace=trace,calibrated=False,live_authorized=False)


def forecast_curve(rows, query, *, move_threshold=.02, **kwargs):
    """Endpoint probabilities by elapsed horizon, not first-passage probabilities."""
    from math import log1p
    threshold=number(move_threshold)
    if not 0<threshold<1: raise ValueError('threshold must be between zero and one')
    rows=list(rows); results=[]
    for h in (kwargs['clock'].horizons if kwargs.get('clock') else HORIZONS):
        r=forecast(rows,query,h,**kwargs)
        if r['status']=='RESEARCH_DISTRIBUTION':
            r['up_at_least_weight']=sum(p['weight'] for p in r['paths'] if p['log_return']>=log1p(threshold))
            r['down_at_least_weight']=sum(p['weight'] for p in r['paths'] if p['log_return']<=log1p(-threshold))
        results.append(r)
    return dict(move_threshold=threshold,horizons=results,first_passage_estimated=False,calibrated=False,live_authorized=False)
