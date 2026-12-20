"""BEN-001/002. Experimental daily price structure on R38 validated session sequences.

The rules are research choices. No social post, fill or claimed win is a label.
"""
from collections import Counter
from math import isfinite
from statistics import mean, median

VERSION = "BEN_DAILY_1"
READY = "STRUCTURE_RESEARCH"


def _channel(history, n):
    # Fit on prior sessions only. Project the median half-window slope one day.
    rows = history[-n:]
    half = n // 2
    closes = [b["close"] for b in rows]
    slope = (median(closes[half:]) - median(closes[:half])) / half
    highs = [b["high"] + (n-i)*slope for i,b in enumerate(rows)]
    lows = [b["low"] + (n-i)*slope for i,b in enumerate(rows)]
    lo, hi = min(lows), max(highs)
    atr = mean(max(b["high"],a["close"])-min(b["low"],a["close"])
               for a,b in zip(rows[-15:-1],rows[-14:]))
    if atr <= 0 or hi <= lo or lo <= 0:
        raise ValueError("unsupported channel")
    return dict(support=lo, resistance=hi, midpoint=(lo+hi)/2, slope=slope,
                atr=atr, support_tests=sum(x <= lo+.25*atr for x in lows),
                resistance_tests=sum(x >= hi-.25*atr for x in highs))


def _setup(rows):
    prior, last = rows[:-1], rows[-1]
    fast, slow = (_channel(prior,n) for n in (20,60))
    hi, lo, mid, atr = (fast[k] for k in ("resistance","support","midpoint","atr"))
    close = last["close"]
    above, below = last["high"] > hi, last["low"] < lo
    recent = close - prior[-3]["close"]
    earlier = prior[-3]["close"] - prior[-6]["close"]
    fading = (earlier > 0 and recent < earlier) or (earlier < 0 and recent > earlier)
    regime = "RANGE" if abs(slow["slope"])*20 < 2*atr else ("RISING" if slow["slope"]>0 else "FALLING")
    setup, side, target, invalid = "NO_SETUP", 0, None, None
    if above and below:
        setup = "OUTSIDE_BAR_UNRESOLVED"
    elif close > hi or close < lo:
        side = 1 if close > hi else -1
        setup = "BREAKOUT" if side == 1 else "BREAKDOWN"
        target, invalid = close+side*atr, hi if side==1 else lo
    elif above and mid < close < hi:
        setup, side, target, invalid = "FAILED_BREAKOUT", -1, mid, last["high"]
    elif below and lo < close < mid:
        setup, side, target, invalid = "FAILED_BREAKDOWN", 1, mid, last["low"]
    elif last["high"] >= hi-.25*atr and mid < close < hi and earlier > 0 and fading:
        setup, side, target, invalid = "UPPER_REJECTION", -1, mid, hi
    elif last["low"] <= lo+.25*atr and lo < close < mid and earlier < 0 and fading:
        setup, side, target, invalid = "LOWER_REJECTION", 1, mid, lo
    if target is not None and target <= 0:
        raise ValueError("invalid projection")
    volume = median(b["volume"] for b in prior[-20:])
    return dict(setup=setup, regime=regime, direction=side, target=target,
                invalidation=invalid, adjusted_close=close, channel20=fast, channel60=slow,
                momentum_fading=fading, relative_volume=last["volume"]/volume if volume else None,
                trend_conflict=bool(side and ((regime=="RISING" and side<0) or (regime=="FALLING" and side>0))))


def outcome(case, future):
    """Classify first barrier. Daily candles cannot resolve a double touch."""
    side = case["direction"]
    if not side:
        return "NO_SETUP", None
    for i, bar in enumerate(future, 1):
        high, low = (bar["high"],bar["low"]) if side>0 else (bar["low"],bar["high"])
        hit = side*(high-case["target"]) >= 0
        failed = side*(low-case["invalidation"]) <= 0
        if hit or failed:
            return ("AMBIGUOUS" if hit and failed else "TARGET" if hit else "INVALIDATED"), i
    return "TIMEOUT", None


def analyze(data, relative):
    bars = data["bars"]
    result = dict(version=VERSION, symbol=data["symbol"], session=data["days"][-1],
                  history_fingerprint=data["fingerprint"], calibrated=False, decision="PASS",
                  execution_authorized=False, basis="Adjusted daily OHLC, reconstructed vintage",
                  options="BLOCKED_PENDING_VERIFIED_CONTRACT_PATHS")
    if len(bars)<61:
        return dict(result,status="WARMUP")
    try:
        for b in bars:
            o,h,l,c,v = (b[k] for k in ("open","high","low","close","volume"))
            if not all(type(x) in (float,int) and isfinite(x) for x in (o,h,l,c,v)):
                raise ValueError()
            if not (0<l<=min(o,c)<=max(o,c)<=h and v>=0):
                raise ValueError()
        case = _setup(bars)
        residual = relative.get("latest_residual_pct") if relative.get("status")=="ALIGNED_BETA_RESIDUAL" else None
        aligned = None if residual is None or not case["direction"] else residual*case["direction"]>0
        counts, times = Counter(), []
        # Nonoverlapping forward windows ending strictly before the query bar.
        next_index = 60
        if case["direction"]:
            for i in range(60,len(bars)-6):
                if i < next_index:
                    continue
                try:
                    old = _setup(bars[i-60:i+1])
                except ValueError:
                    continue
                if (old["setup"],old["regime"]) != (case["setup"],case["regime"]):
                    continue
                label, elapsed = outcome(old,bars[i+1:i+6])
                counts[label] += 1
                if label=="TARGET":
                    times.append(elapsed)
                next_index = i+5
        return dict(result,**case,status=READY,benchmark_confirms=aligned,
                    benchmark=relative.get("benchmark"),horizon_sessions=5,
                    matched_paths=sum(counts.values()),outcomes=dict(counts),
                    median_sessions_to_target=median(times) if times else None)
    except (ValueError,KeyError,ArithmeticError,TypeError):
        return dict(result,status="UNSUPPORTED_OHLCV")


def track(db, model, data, at, cal):
    """Freeze one pre-open scenario per session. Never overwrite a prior vintage."""
    import json
    from ameiva_integrity import stamp
    db.execute("""CREATE TABLE IF NOT EXISTS ben_paths(
        symbol TEXT,version TEXT,basis TEXT,created TEXT,payload TEXT,
        PRIMARY KEY(symbol,version,basis))""")
    db.execute("""CREATE TABLE IF NOT EXISTS ben_results(
        symbol TEXT,version TEXT,basis TEXT,observed TEXT,label TEXT,elapsed INTEGER,
        source TEXT,PRIMARY KEY(symbol,version,basis))""")
    symbol = data["symbol"]
    days = data["days"]
    if model["symbol"] != symbol or model["history_fingerprint"] != data["fingerprint"]:
        return
    rows = db.execute("""SELECT p.basis,p.payload FROM ben_paths p LEFT JOIN ben_results r
        USING(symbol,version,basis) WHERE p.symbol=? AND p.version=? AND r.label IS NULL
        AND p.created<=?""",(symbol,VERSION,at.isoformat()))
    for basis, raw in rows.fetchall():
        if basis not in days:
            continue
        i = days.index(basis)
        future = data["bars"][i+1:i+6]
        if len(future)!=5:
            continue
        case = json.loads(raw)
        # Avoid scoring against revised or differently adjusted price histories.
        if case["adjusted_close"] != data["bars"][i]["close"]:
            label, elapsed = "REVISED_BASIS", None
        elif model.get("benbsp",{}).get("status")!=READY:
            continue
        else:
            label, elapsed = outcome(case,future)
        db.execute("INSERT OR IGNORE INTO ben_results VALUES(?,?,?,?,?,?,?)",
                   (symbol,VERSION,basis,at.isoformat(),label,elapsed,data["fingerprint"]))
    case = model.get("benbsp",{})
    basis = days[-1]
    if (case.get("status")==READY and case.get("version")==VERSION and case.get("symbol")==symbol
            and case.get("session")==basis and case.get("history_fingerprint")==data["fingerprint"]
            and stamp(data["captured_at"])<=stamp(model["computed_at"])<=at
            and at<cal.session_open(cal.next_session(basis)).to_pydatetime()):
        db.execute("INSERT OR IGNORE INTO ben_paths VALUES(?,?,?,?,?)",
                   (symbol,VERSION,basis,at.isoformat(),json.dumps(case,allow_nan=False)))


def report(db, at):
    import json
    result = dict(frozen=0, outcomes={}, by_setup={}, calibrated=False, execution_authorized=False)
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='ben_paths'").fetchone():
        return result
    for raw,label in db.execute("""SELECT p.payload,r.label FROM ben_paths p LEFT JOIN ben_results r
            ON p.symbol=r.symbol AND p.basis=r.basis AND p.version=r.version AND r.observed<=?
            WHERE p.created<=? AND p.version=?""",(at,at,VERSION)):
        case = json.loads(raw)
        result["frozen"] += 1
        if label:
            group = (case["setup"],case["regime"],str(case["benchmark_confirms"]))
            for counts in (result["outcomes"],result["by_setup"].setdefault("/".join(group),{})):
                counts[label] = counts.get(label,0)+1
    return result


def event_context(root, symbol, decision):
    """Only link an already computed daily snapshot observable by event time."""
    from astronaut_quant_r38 import read_models
    from ameiva_integrity import stamp
    row = read_models(root,decision)["rows"].get(symbol,{})
    case = row.get("benbsp",{})
    if (case.get("status")!=READY or row.get("status")!="MODELS_COMPUTED"
            or stamp(row["computed_at"])>decision or stamp(row["daily_captured_at"])>decision):
        return None
    return {k:case[k] for k in ("version","session","symbol","history_fingerprint","direction",
                                "setup","regime","trend_conflict","benchmark_confirms")}


def exit_comparison(source, case, entry, final, at):
    """BEN-003: compare two whole contracts vs one early and one final exit."""
    from datetime import timedelta
    from ameiva_integrity import stamp
    from astronaut_shadow_r45 import first_quote, score
    if not entry or not final:
        return dict(status="MISSING_ENDPOINT")
    early = first_quote(source,case["contract_id"],stamp(case["early_at"])+timedelta(seconds=1),at)
    if not early or not stamp(entry["received"]) < stamp(early["exchange_at"]) < stamp(final["exchange_at"]):
        return dict(status="MISSING_INTERMEDIATE_QUOTE")
    first, last = (score(case,entry,q) for q in (early,final))
    return dict(status="HYPOTHETICAL_TWO_CONTRACTS",intermediate=early,
                fixed_net=2*last["net"],scaled_net=first["net"]+last["net"],
                incremental_net=first["net"]-last["net"],fills_verified=False)
