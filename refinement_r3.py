"""R3 research primitives. Independent hypotheses, not trader rule replication.
No model fitting, broker connectivity, or production promotion.
"""
from datetime import datetime, timedelta
from math import isfinite, log, floor, ceil
from statistics import mean
from collections import defaultdict
from validation_diagnostics import paired_benchmark

FAMILIES = ("catalyst_divergence", "structure", "compression_rs_mfi",
            "flow_proxy", "failure_exit", "catalyst_decay",
            "contract_policy", "portfolio_stress")

def stamp(value):
    t = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if t.utcoffset() is None:
        raise ValueError("timezone required")
    return t

def num(x):
    if type(x) not in (int, float) or not isfinite(x):
        raise ValueError("finite numeric input required")
    return float(x)

def known(r, at):
    if (r.get("verified") is not True or r.get("rights_cleared") is not True
        or not r.get("source_id") or not r.get("fingerprint")
        or not stamp(r["asof"]) <= stamp(r["available_at"]) <= at):
        raise ValueError("unverified, unlicensed or future input")

def catalyst_divergence(expectation, release, reaction, *, decision_at):
    """Same issuer/metric/period, pre-release consensus, actual, observed reaction.
    Surprise scaled by predeclared historical dispersion; no fitted return mapping.
    """
    at = stamp(decision_at)
    for r in (expectation, release, reaction):
        known(r, at)
    keys = ("issuer", "metric", "fiscal_period", "unit")
    if any(not expectation.get(k) or len({r[k] for r in (expectation, release, reaction)}) != 1 for k in keys):
        raise ValueError("catalyst identity")
    if not (stamp(expectation["available_at"]) < stamp(release["asof"])
            <= stamp(release["available_at"]) <= stamp(reaction["asof"])):
        raise ValueError("catalyst vintage order")
    scale = num(expectation["historical_error_scale"])
    if scale <= 0:
        raise ValueError("missing pre-event scale")
    s = (num(release["value"]) - num(expectation["value"])) / scale
    p, q = num(reaction["spot_before"]), num(reaction["spot_after"])
    if min(p, q) <= 0 or not stamp(reaction["before_at"]) < stamp(release["asof"]):
        raise ValueError("reaction price or pre-event time")
    excess = log(q / p) - num(reaction["benchmark_log_return"])
    return dict(surprise_z=s, excess_log_return=excess,
                sign_disagreement=(s * excess < 0), live_authorized=False)

def _bars(rows, at, *, count=22, minutes=5):
    past = []
    for r in rows:
        if stamp(r["available_at"]) > at:
            continue
        known(r, at)
        end = stamp(r["asof"])
        if end > at:
            raise ValueError("future bar")
        o,h,l,c,v = (num(r[k]) for k in ("open","high","low","close","volume"))
        if min(o,h,l,c) <= 0 or l > min(o,c) or h < max(o,c) or v < 0:
            raise ValueError("invalid OHLCV")
        past.append((end,o,h,l,c,v,r["session"]))
    past.sort()
    if len({x[0] for x in past}) != len(past):
        raise ValueError("duplicate bars")
    b = past[-count:]
    if (len(b) != count or len({x[6] for x in b}) != 1
        or not 0 <= (at-b[-1][0]).total_seconds() <= minutes*60
        or any(y[0]-x[0] != timedelta(minutes=minutes) for x,y in zip(b,b[1:]))):
        raise ValueError("insufficient, stale, or noncontiguous bars")
    return b

def technical_features(stock, benchmark, *, decision_at):
    """22 completed aligned five-minute bars; generic, not proprietary setups.
    Last bar tests levels formed exclusively from previous 20 bars.
    """
    at = stamp(decision_at)
    b, m = _bars(stock,at), _bars(benchmark,at)
    if [(x[0],x[6]) for x in b] != [(x[0],x[6]) for x in m]:
        raise ValueError("benchmark alignment")
    prior, last = b[1:-1], b[-1]
    hi, lo = max(x[2] for x in prior), min(x[3] for x in prior)
    tr = [max(y[2]-y[3],abs(y[2]-x[4]),abs(y[3]-x[4])) for x,y in zip(b,b[1:])]
    atr = mean(tr[:-1])
    if atr <= 0 or hi <= lo:
        raise ValueError("degenerate price range")
    typical = [(x[2]+x[3]+x[4])/3 for x in b]
    pos = neg = 0.
    for i in range(len(b)-14,len(b)):
        flow = typical[i]*b[i][5]
        if typical[i]>typical[i-1]: pos += flow
        if typical[i]<typical[i-1]: neg += flow
    if pos+neg <= 0:
        raise ValueError("undefined MFI")
    return dict(sweep_reclaim_up=last[3]<lo<last[4],
                sweep_reclaim_down=last[2]>hi>last[4],
                channel_position=(last[4]-lo)/(hi-lo),
                distance_to_high_atr=(hi-last[4])/atr,
                distance_to_low_atr=(last[4]-lo)/atr,
                compression_ratio=mean(tr[-6:-1])/mean(tr[:-6]) if mean(tr[:-6])>0 else None,
                expansion_ratio=tr[-1]/atr,
                relative_strength_30m=log(last[4]/b[-7][4])-log(m[-1][4]/m[-7][4]),
                mfi14=100*pos/(pos+neg),
                live_authorized=False)

def contract_policy_arms(chain, *, decision_at, symbol, side, spot, risk_budget,
                         target_at, fee=.65, slip=.02, max_age_seconds=30):
    """Same directional signal and debit cap; integer lots, no forced selection.
    Compare moneyness, delta and DTE separately. No use of future outcome.
    """
    at, target = stamp(decision_at), stamp(target_at)
    spot,budget,fee,slip,age = map(num,(spot,risk_budget,fee,slip,max_age_seconds))
    if min(spot,budget,age)<=0 or min(fee,slip)<0 or target<=at or side not in ("C","P"):
        raise ValueError("invalid policy configuration")
    eligible=[]; seen=set(); rejected={}
    for r in chain:
        cid=r["id"]
        if not cid or cid in seen: raise ValueError("duplicate contract")
        seen.add(cid)
        try:
            known(r,at)
            expiry=stamp(r["expires_at"])
            if (r["symbol"]!=symbol or r["side"]!=side or r["multiplier"]!=100
                or r.get("standard_deliverable") is not True or expiry<=target
                or not 0<=(at-stamp(r["asof"])).total_seconds()<=age):
                raise ValueError("contract identity, expiry or freshness")
            bid,ask,k,d = map(num,(r["bid"],r["ask"],r["strike"],r["delta"]))
            if (not 0<bid<=ask or k<=0 or not 0<abs(d)<=1 or (d>0)!=(side=="C")
                or (ask-bid)/((ask+bid)/2)>.12):
                raise ValueError("quote or delta")
            size=min(num(r["ask_size"]),num(r["bid_size"]))
            if size<1 or size!=int(size): raise ValueError("size")
            cost=(ask+slip)*100+fee
            qty=min(floor(budget/cost),int(size))
            if qty<1: raise ValueError("risk budget")
            mon=log(k/spot)*(1 if side=="C" else -1)
            dte=(expiry-at).total_seconds()/86400
            eligible.append(dict(id=cid,moneyness=mon,delta=abs(d),dte=dte,
                                 qty=qty,debit=qty*cost,spread=(ask-bid)/((ask+bid)/2)))
        except (ValueError,KeyError,TypeError,AttributeError) as exc:
            rejected[cid]=str(exc)
    arms={}
    def choose(name, pool, key):
        arms[name]=min(pool,key=lambda x:(key(x),x["spread"],x["id"])) if pool else None
    choose("ATM",[x for x in eligible if abs(x["moneyness"])<=.01],lambda x:abs(x["moneyness"]))
    choose("OTM",[x for x in eligible if x["moneyness"]>.01],lambda x:abs(x["moneyness"]-.03))
    choose("ITM",[x for x in eligible if x["moneyness"]<-.01],lambda x:abs(x["moneyness"]+.03))
    for d in (.25,.50,.75):
        choose("DELTA_"+str(d),eligible,lambda x:abs(x["delta"]-d))
    for name,lo,hi in (("DTE_0",0,1),("DTE_1_7",1,8),("DTE_8_21",8,22)):
        choose(name,[x for x in eligible if lo<=x["dte"]<hi],lambda x:abs(x["delta"]-.5))
    return dict(arms=arms,rejected=rejected,risk_budget=budget,live_authorized=False)

def ablation_summary(rows, *, expected_ids, families=FAMILIES, draws=2000):
    """Full D versus each independently refit leave-one-family-out policy.
    Same slots, PASS=0, unresolved=None. Bonferroni simultaneous lower bounds
    are NOT estimated here; nominal intervals are exploratory only.
    """
    rows=list(rows); ids=list(expected_ids); families=tuple(families)
    if not families or len(set(families))!=len(families) or not set(families)<=set(FAMILIES):
        raise ValueError("unknown or duplicate ablation family")
    if not ids or len(set(ids))!=len(ids) or len(rows)!=len(ids) or {r["id"] for r in rows}!=set(ids):
        raise ValueError("incomplete frozen cohort")
    for r in rows:
        if not r.get("cluster") or set(r["without"])!=set(families):
            raise ValueError("missing cluster or ablation arm")
    return dict(comparisons={f:paired_benchmark([
        dict(id=r["id"],cluster=r["cluster"],candidate=r["full"],baseline=r["without"][f])
        for r in rows],expected_ids=ids,draws=draws) for f in families},
        inference="EXPLORATORY_NOMINAL_CI_ONLY",promotion_authorized=False,live_authorized=False)

def joint_stress(positions, scenarios, *, account_equity, alpha=.95):
    """Shared scenario P&L per position in dollars, not independent marginal shocks.
    Discrete weighted expected shortfall; caller supplies lawful repricing paths.
    """
    eq,alpha=num(account_equity),num(alpha)
    if eq<=0 or not 0<alpha<1: raise ValueError("risk configuration")
    positions=list(positions); scenarios=list(scenarios)
    ids=[p["id"] for p in positions]
    if not ids or len(set(ids))!=len(ids) or not scenarios: raise ValueError("position/scenario cohort")
    gross=0.; issuer=defaultdict(float); sector=defaultdict(float)
    for p in positions:
        debit=num(p["debit"])
        if debit<=0 or not p["issuer"] or not p["sector"] or p.get("long_only") is not True:
            raise ValueError("position risk")
        gross+=debit; issuer[p["issuer"]]+=debit; sector[p["sector"]]+=debit
    dist=[]
    for s in scenarios:
        w=num(s["weight"])
        if w<=0 or set(s["pnl"])!=set(ids): raise ValueError("scenario coverage")
        vals=[num(s["pnl"][p["id"]]) for p in positions]
        if any(v < -num(p["debit"]) for v,p in zip(vals,positions)):
            raise ValueError("long premium loss exceeds debit")
        dist.append((-sum(vals),w))
    if abs(sum(w for _,w in dist)-1)>1e-9: raise ValueError("scenario weights")
    remaining=1-alpha; tail=0.
    for loss,w in sorted(dist,reverse=True):
        take=min(w,remaining);tail+=take*loss;remaining-=take
        if remaining<=1e-12: break
    return dict(expected_shortfall=max(0.,tail/(1-alpha)),gross_debit=gross,
                equity_fraction=gross/eq,issuer_debit=dict(issuer),sector_debit=dict(sector),
                worst_scenario_loss=max(0.,max(x for x,_ in dist)),
                calibrated=False,live_authorized=False)
