"""Small read-only intraday view. Descriptive bias and expiration scenarios stay separate from alerts."""
from collections import Counter, defaultdict
from datetime import timedelta
import math
import re
from threading import Lock

from ameiva_integrity import current_session, stamp
from ameiva_managed_scanner import UNIVERSE
from ameiva_unified_r5 import snapshot
from ameiva_scenario_r28 import FEE_PER_CONTRACT, SLIP_PER_SHARE

SAFE = {"decision": "PASS", "execution_authorized": False, "verified_ev": False}
SYMBOL = re.compile(r"[A-Z][A-Z0-9]{0,5}")


def number(x):
    return isinstance(x, (float, int)) and not isinstance(x, bool) and math.isfinite(x)


def reconcile(sources, at):
    """Pick one whole row per ticker. File write time is never market time."""
    groups = defaultdict(list)
    issues = Counter()
    for path, feed in sources.items():
        rows = feed["rows"]
        counts = Counter(r["ticker"] for r in rows)
        issues["parse_errors"] += feed.get("rejected_row_count", 0)
        for r in rows:
            if not r["ticker"] or counts[r["ticker"]] != 1:
                issues["duplicate_or_empty"] += 1
            elif r["age_seconds"] < 0 or r["freshness_status"] == "FUTURE_OBSERVATION":
                issues["future"] += 1
            elif r["price"] <= 0 or stamp(r["bar_end_at"]).second or stamp(r["bar_end_at"]).microsecond:
                issues["invalid_bar"] += 1
            else:
                groups[r["ticker"]].append(dict(r, source_file=path))
    result = []
    for symbol, options in sorted(groups.items()):
        latest = max(stamp(r["bar_end_at"]) for r in options)
        tied = [r for r in options if stamp(r["bar_end_at"]) == latest]
        selected = tied[0]
        if any(not math.isclose(r["price"], selected["price"], rel_tol=1e-6, abs_tol=.0001) for r in tied):
            issues["price_conflict"] += 1
            selected = dict(selected, fresh=False, signal="PASS_CONFLICT",
                            freshness_status="PRICE_CONFLICT", price=None, change=None,
                            momentum_5m_pct=None, momentum_15m_pct=None, vwap_est=None,
                            opening_low=None, opening_high=None, gap_pct=None, intraday_pct=None)
        result.append(selected)
    fresh = [r for r in result if r["fresh"]]
    paths = {r["source_file"] for r in fresh or result}
    session = current_session(at)
    status = ("REGULAR_SESSION_RECENT_BARS_UNVERIFIED" if fresh else "MISSING" if not result
              else "AFTER_HOURS_OBSERVATIONS_ONLY" if session["state"] != "REGULAR" and any(r["session_class"]=="AFTER_HOURS" for r in result)
              else "SESSION_CLOSED_OR_NOT_OPEN" if session["state"] != "REGULAR" else "STALE_OR_MISSING")
    return dict(status=status, rows=result, current_session=session, quote_verified=False,
                scanner_path=next(iter(paths)) if len(paths)==1 else "MULTIPLE" if paths else None,
                fresh_regular_count=len(fresh), source="Reported minute bars by symbol",
                raw_row_count=sum(x.get("raw_row_count",0) for x in sources.values()),
                rejected_row_count=sum(issues.values()), diagnostics=dict(issues),
                file_written_at=max((x.get("file_written_at","") for x in sources.values()), default="") or None)


class Focus:
    """A local, expiring preference for the second subscription slot only."""
    def __init__(self):
        self.lock = Lock()
        self.choice = {}

    def get(self, at):
        with self.lock:
            if self.choice and not stamp(self.choice["set_at"]) <= at < stamp(self.choice["until"]):
                self.choice = {}
            return self.choice.copy()

    def set(self, symbol, at, market):
        if not isinstance(symbol, str):
            raise ValueError("Invalid ticker")
        choice = {}
        if symbol:
            allowed = set(UNIVERSE) | {r["ticker"] for r in market["rows"] if r.get("fresh") and r.get("sector") != "MACRO"}
            if not SYMBOL.fullmatch(symbol) or symbol not in allowed or symbol == "SPY":
                raise ValueError("Choose a tracked US symbol. SPY already has a slot.")
            close = market.get("current_session",{}).get("session_close_at")
            if not close or market["current_session"]["state"] != "REGULAR":
                raise ValueError("The option worker runs during regular hours.")
            choice = {"symbol":symbol,"set_at":at.isoformat(),"until":min(at+timedelta(minutes=20),stamp(close)).isoformat()}
        with self.lock:
            self.choice = choice
        return dict(SAFE, focus=choice)


def benchmark_for(r):
    if r["sector"] in ("SEMIS","SEMI_EQUIPMENT") or r["ticker"] in ("NVDA","AVGO"):return "SMH"
    return "SPY" if r["ticker"]=="QQQ" else "QQQ"


def direction(r, rows, at, *, interval=60):
    """Require a completed stock bar, synchronized benchmark, trend and relative momentum."""
    sym = r["ticker"]
    benchmark = benchmark_for(r)
    age_limit = 300 if interval==300 else 120
    out = dict(bias="WAIT", benchmark=benchmark, evidence=[], invalidation=None, relative_15=None,
               relative_5=None, relative_day=None, structure=None, **SAFE)
    if not r["fresh"] or r["session_class"]!="REGULAR" or not 0 <= (at-stamp(r["bar_end_at"])).total_seconds() < age_limit:
        return dict(out, reason="No recent regular-session minute bar. Chart history stays separate.")
    p, v, m5, m15 = (r.get(k) for k in ("price","vwap_est","momentum_5m_pct","momentum_15m_pct"))
    ref = rows.get(benchmark)
    end = stamp(r["bar_end_at"])
    expiry = min(end+timedelta(seconds=age_limit),stamp(r["session_close_at"]))
    out.update(valid_until=expiry.isoformat())
    if not SYMBOL.fullmatch(sym) or r.get("sector") == "MACRO":
        return dict(out,reason="Outside the US stock and ETF screen.")
    if not (ref and ref["fresh"] and ref["session_class"]=="REGULAR" and stamp(ref["bar_end_at"])==end):
        return dict(out,reason=f"Waiting for {benchmark} to close the same minute.")
    b5,b15 = ref.get("momentum_5m_pct"),ref.get("momentum_15m_pct")
    if number(r.get("change")) and number(ref.get("change")):
        out["relative_day"] = r["change"]-ref["change"]
    if not all(map(number,(p,v,m5,m15,b5,b15))) or p<=0 or v<=0:
        return dict(out,reason="Need VWAP and complete 5- and 15-minute returns for both symbols.")
    rel = m15-b15
    hi,lo = r.get("opening_high"),r.get("opening_low")
    def sign(x):
        return 1 if x>0 else -1 if x<0 else 0
    measures = [("Price vs VWAP",100*(p/v-1),"%"),("5 min",m5,"%"),("15 min",m15,"%"),
                ("15 min vs "+benchmark,rel," pp")]
    out.update(relative_15=rel, relative_5=m5-b5,
               evidence=[dict(label=k,value=x,unit=u,sign=sign(x)) for k,x,u in measures])
    if number(hi) and number(lo) and hi>=lo>0:
        out["structure"]="Above opening range" if p>hi else "Below opening range" if p<lo else "Inside opening range"
    if all(x>0 for _,x,_ in measures):
        out.update(bias="BULLISH",reason=f"Above VWAP with both timeframes rising and a 15-minute lead over {benchmark}.",
                   invalidation=f"A minute close at or below ${v:.2f}, a flat or falling interval, or loss of the lead over {benchmark}.")
    elif all(x<0 for _,x,_ in measures):
        out.update(bias="BEARISH",reason=f"Below VWAP with both timeframes falling and a 15-minute lag behind {benchmark}.",
                   invalidation=f"A minute close at or above ${v:.2f}, a flat or rising interval, or recovery against {benchmark}.")
    else:
        out.update(bias="MIXED",reason="VWAP, momentum and relative strength do not all point the same way.")
    return out


def compare_strikes(results):
    """Compare neighboring strikes using observed bid vs ask, never last trade or midpoint."""
    groups=defaultdict(list)
    for item in results:
        if "cost" in item:
            groups[item["underlying"],item["expiry"],item["side"]].append(item)
            item.update(spread_check="No matched neighbor",neighbor_count=0)
    for (_,_,side), group in groups.items():
        group.sort(key=lambda r:r["strike"],reverse=side=="PUT")
        for richer,cheaper in zip(group,group[1:]):
            if abs((stamp(richer["received_at"])-stamp(cheaper["received_at"])).total_seconds())>2:
                continue
            width=abs(richer["strike"]-cheaper["strike"])
            conflict=cheaper["bid"]>richer["ask"]+.00001 or richer["bid"]-cheaper["ask"]>width+.00001 or not width
            for item in (richer,cheaper):
                item["neighbor_count"]+=1
                if conflict:
                    item.update(review=False,reason="Adjacent strike prices disagree",spread_check="Conflict")
                elif item["spread_check"]!="Conflict":
                    item["spread_check"]="Consistent"
    return results


def screen(books, scenarios, rows, at):
    """Rank only matched conditional scenarios, never a raw book or a disconnected snapshot."""
    matching = {c["contract_id"]:c for c in scenarios.get("rows",[]) if c.get("still_matches_book")}
    catalog = books.get("discovery",{}).get("contracts",{})
    results = []
    for q in books["rows"]:
        cid = q["code"]
        meta = catalog.get(cid,{})
        sym = q.get("underlying")
        r = rows.get(sym,{})
        item = {k:q.get(k) for k in ("code","underlying","bid","ask","spread","bid_size","ask_size","received_at","recent_receipt")}
        item.update({k:meta.get(k) for k in ("side","expiry","strike","reported_iv","snapshot_at","size_basis")})
        item.update(SAFE, review=False, reason="Waiting for a recent two-sided push", scenario=None)
        results.append(item)
        if not books.get("active") or not q.get("recent_receipt"):continue
        expiry = stamp(q["received_at"])+timedelta(seconds=10)
        if not stamp(q["received_at"])<=at<expiry:continue
        item["valid_until"] = expiry.isoformat()
        if not meta or meta.get("underlying")!=sym or not meta.get("identity_matched"):
            item["reason"]="Missing or conflicting contract identity"
            continue
        if not meta.get("reported_standard") or meta.get("reported_size")!=100 or meta.get("scenario_multiplier")!=100:
            item["reason"]="Standard 100-share terms unavailable"
            continue
        bid,ask,k = q["bid"],q["ask"],meta["strike"]
        if not all(number(x) and x>0 for x in (bid,ask,k)) or bid>=ask or ask<.10 or (ask-bid)/ask>.12:
            item["reason"]="Spread or premium outside screen"
            continue
        sign = 1 if meta["side"]=="CALL" else -1
        risk = 100*(ask+SLIP_PER_SHARE)+FEE_PER_CONTRACT
        item.update(cost=round(risk,2), breakeven=k+sign*risk/100, double_at=k+sign*2*risk/100,
                    spread_pct=100*(ask-bid)/ask)
        c = matching.get(cid)
        if not r.get("fresh"):
            item["reason"]="Waiting for a regular-session stock bar"
        elif not c or c.get("capture_id")!=q.get("capture_id") or c["bid"]!=bid or c["ask"]!=ask:
            item["reason"]=scenarios.get("rejections",{}).get(cid) or "Waiting for a matching scenario"
        elif (c["underlying"]!=sym or c["strike"]!=k or c["expiry"]!=meta["expiry"] or c["side"]!=meta["side"]
              or c["spot"]!=r["price"] or stamp(c["spot_bar_end_at"])!=stamp(r["bar_end_at"])):
            item["reason"]="Stock or contract changed. Recomputing."
        elif not 0<=(at-stamp(c["spot_bar_end_at"])).total_seconds()<90:
            item["reason"]="Stock bar aged out"
        else:
            expiry=min(expiry,stamp(c["decision_at"])+timedelta(seconds=20),
                       stamp(r["bar_end_at"])+timedelta(seconds=90),stamp(r["session_close_at"]))
            if not stamp(c["decision_at"])<=at<expiry:continue
            item.update(scenario=c, valid_until=expiry.isoformat(), stress_pct=100*c["stress_mean_pnl"]/c["stress_entry_cost"])
            if c["scenario_status"]!="INVESTIGATE_UNVALIDATED":
                item["reason"]="Baseline, conditional or stress mean failed"
            elif c["conditional_median_pnl"]<=0:
                item["reason"]="Median scenario loses or breaks even"
            elif r["read"]["bias"]!=("BULLISH" if sign==1 else "BEARISH"):
                item["reason"]="Stock direction does not confirm"
            else:
                item.update(review=True, reason="Aligned direction and positive median, baseline and stressed means")
    return sorted(compare_strikes(results),key=lambda x:(not x["review"],x["scenario"] is None,-x.get("stress_pct",0),x["code"]))


def build_pulse(market, at, view, monitor, jobs, focus):
    session=market["current_session"]
    books=view.snapshot(at,session["state"]=="REGULAR")
    scenarios=monitor.snapshot(at)
    rows={r["ticker"]:dict(r) for r in market["rows"]}
    for r in rows.values():
        r["read"]=direction(r,rows,at)
    tape=snapshot(market,at)
    worker=jobs.get("market",{})
    result=worker.get("result") or {}
    options=screen(books,scenarios,rows,at)
    if not books["active"]:
        for item in options:item["recent_receipt"]=False
    return dict(SAFE, asof=at.isoformat(),session=session,rows=rows,focus=focus,
                regime=tape.get("market_regime"),aligned=tape.get("coverage",{}).get("aligned_rows",0),
                scan=dict(fresh=market["fresh_regular_count"],issues=market["diagnostics"],
                          errors=dict(Counter(result.get("errors",{}).values())),missing_close=result.get("missing_prior_close"),
                          status=worker.get("error") or result.get("status","WAITING"),last=worker.get("last_success")),
                options=options,book_status=books["status"],coverage=books["discovery"].get("coverage_symbols",[]) if books["active"] else [],
                scenario_status=scenarios["status"],journal=scenarios.get("journal_counts",{}),
                failures=scenarios.get("rejections",{}),
                rotating="moomoo_raw" in jobs)


def chart_read(symbol, chart, get_chart, at):
    """Independent descriptive fallback. Never insert chart observations in the scanner."""
    from noesis_chart_intelligence import analyze
    if chart.get("frame")!="1D" or chart.get("symbol")!=symbol or len(chart.get("bars",[]))<4:
        return None
    def extract(s, blob):
        if blob.get("frame")!="1D" or blob.get("symbol")!=s:return None
        value=analyze([dict(b,start_at=b["at"]) for b in blob.get("bars",[])],at)
        if not value.get("signal_eligible") or value["age_seconds"]>=300:return None
        return dict(value,ticker=s,price=value["spot"],sector=UNIVERSE.get(s,"OTHER"),
                    fresh=True,session_class="REGULAR",bar_end_at=value["last_completed_at"])
    stock=extract(symbol,chart)
    if not stock:return None
    peer=benchmark_for(stock)
    ref=extract(peer,get_chart(peer,"1D",at))
    if not ref or ref["bar_end_at"]!=stock["bar_end_at"]:return None
    read=direction(stock,{peer:ref},at,interval=300)
    if read["bias"]=="WAIT":return None
    return dict(read,vwap_est=stock["vwap_est"],end_at=stock["bar_end_at"],source="5m chart only",
                invalidation=read["invalidation"].replace("A minute close","A 5-minute close") if read["invalidation"] else None)
