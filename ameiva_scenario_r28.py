"""Exploratory underlying-close payoff scenarios; no exchange-authenticated EV or orders."""
import json, math, re, sqlite3, shutil, threading, time
from collections import Counter, defaultdict, OrderedDict
from datetime import datetime,timedelta,timezone,date
from pathlib import Path
from statistics import mean,median
from zoneinfo import ZoneInfo
ET=ZoneInfo("America/New_York")
MIN_SAMPLES=18
MIN_CONDITIONAL=10
MAX_HISTORY=12
MIN_FREE=1024**3
FEE_PER_CONTRACT=1.30 # illustrative round-trip commission/fees, not user-specific
SLIP_PER_SHARE=.02

def finite(v):
    return isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v)

def stamp(v):
    t=v if isinstance(v,datetime) else datetime.fromisoformat(str(v).replace("Z","+00:00"))
    if t.tzinfo is None:raise ValueError("aware timestamp required")
    return t.astimezone(timezone.utc)

def read_history(symbol):
    import yfinance as yf
    return yf.Ticker(symbol).history(period="60d",interval="5m",auto_adjust=True,prepost=False,actions=True,timeout=12)

def normalize_history(frame,at,bounds):
    """All complete 5m bars, no 600-bar chart cap; gaps and conflicting bars remain missing."""
    groups=defaultdict(dict);conflict=set();bounds_cache={}
    for idx,row in frame.iterrows():
        try:
            t=stamp(idx);day=t.astimezone(ET).date();end=t+timedelta(minutes=5)
            if day not in bounds_cache:bounds_cache[day]=bounds(day)
            b=bounds_cache[day]
            if not b or end>at or not b[0]<=t<end<=b[1] or (t-b[0]).total_seconds()%300:continue
            o,h,l,c,v=(float(row[k]) for k in ("Open","High","Low","Close","Volume"))
            if not all(finite(x) for x in (o,h,l,c,v)) or not 0<l<=min(o,c)<=max(o,c)<=h or v<0:continue
            val=(o,c)
            if t in groups[day] and groups[day][t]!=val:conflict.add(day)
            groups[day][t]=val
        except (TypeError,ValueError,KeyError,OverflowError):continue
    return {d:bars for d,bars in groups.items() if d not in conflict}

def analogs(history,at,offset_minutes,dte,current_momentum,current_intraday,bounds,next_day):
    """One nonoverlapping entry per session; historical outcomes fully before today's session."""
    if dte not in (0,1) or not 20<=offset_minutes<=360 or offset_minutes%5:return [],[]
    today=at.astimezone(ET).date();rows=[];used=set()
    for d in sorted(history,reverse=True):
        if d>=today or d in used:continue
        try:
            target=d if dte==0 else next_day(d)
            if target>=today or target in used or target not in history:continue
            b=bounds(d);tb=bounds(target)
            if not b or not tb or (b[1]-b[0]).total_seconds()!=23400 or (tb[1]-tb[0]).total_seconds()!=23400:continue
            start=b[0]+timedelta(minutes=offset_minutes-5);prev=start-timedelta(minutes=15);last=tb[1]-timedelta(minutes=5)
            entry=history[d][start][1];before=history[d][prev][1];openp=history[d][b[0]][0];end=history[target][last][1]
            if not all(finite(x) and x>0 for x in (entry,before,openp,end)):continue
            # Require the full intraday entry/expiry observation, not endpoints across missing intervals.
            dates=(d,) if target==d else (d,target)
            if any(len(history[dd])!=78 for dd in dates):continue
            ret=end/entry-1;mom=100*(entry/before-1);intraday=100*(entry/openp-1)
            if not -.8<ret<.8:continue
            rows.append({"entry_day":d.isoformat(),"target_day":target.isoformat(),"return":ret,"momentum15":mom,"intraday":intraday})
            used.update(dates)
        except (KeyError,TypeError,ValueError,OverflowError):continue
    if len(rows)<MIN_SAMPLES:return rows,[]
    def scale(k):
        xs=[r[k] for r in rows];m=median(xs)
        return max(.10,1.4826*median(abs(x-m) for x in xs))
    a,b=scale("momentum15"),scale("intraday")
    def dist(r):return math.hypot((r["momentum15"]-current_momentum)/a,(r["intraday"]-current_intraday)/b)
    if not finite(current_momentum) or not finite(current_intraday):return rows,[]
    near=[r for r in sorted(rows,key=lambda r:(dist(r),r["entry_day"])) if dist(r)<=3.5][:20]
    return rows,near if len(near)>=MIN_CONDITIONAL else []

def quantile(values,p):
    s=sorted(values);i=(len(s)-1)*p;j=int(i)
    return s[j]+(s[min(j+1,len(s)-1)]-s[j])*(i-j)

def scenario(spot,meta,quote,baseline,conditional):
    """Underlying regular-close intrinsic value proxy, not actual expiration exercise or fill."""
    side=meta.get("side");strike=meta.get("strike");ask=quote.get("ask");bid=quote.get("bid")
    if side not in ("CALL","PUT") or not all(finite(v) and v>0 for v in (spot,strike,ask,bid)) or bid>=ask:return None
    if not meta.get("reported_standard") or meta.get("reported_size")!=100 or meta.get("scenario_multiplier",meta.get("reported_multiplier"))!=100 or meta.get("reported_multiplier") not in (None,100):return None
    if len(baseline)<MIN_SAMPLES or len(conditional)<MIN_CONDITIONAL:return None
    if (ask-bid)/ask>.12 or ask<.10:return None
    fees=FEE_PER_CONTRACT
    entry=100*(ask+SLIP_PER_SHARE)+fees
    stressed=100*(ask+max(.10,ask-bid))+fees
    def intrinsic(ret):
        s=spot*(1+ret)
        return 100*max(s-strike if side=="CALL" else strike-s,0)
    b=[intrinsic(r["return"])-entry for r in baseline];c=[intrinsic(r["return"])-entry for r in conditional]
    stress=sorted(intrinsic(r["return"])-stressed for r in conditional)
    # Drop best outcome as a crude winner sensitivity; not a statistical confidence interval.
    stress_mean=mean(stress[:-1])
    qualified=mean(b)>0 and mean(c)>0 and stress_mean>0
    return {"scenario_status":"INVESTIGATE_UNVALIDATED" if qualified else "PASS_SCENARIO",
            "double_count":sum(x>=entry for x in c),"total_loss_count":sum(x<=-entry for x in c),
            "baseline_samples":len(b),"conditional_samples":len(c),"baseline_mean_pnl":round(mean(b),2),
            "conditional_mean_pnl":round(mean(c),2),"stress_mean_pnl":round(stress_mean,2),
            "conditional_positive_fraction":round(sum(x>0 for x in c)/len(c),4),"conditional_p10_pnl":round(quantile(c,.1),2),
            "conditional_median_pnl":round(median(c),2),"premium_and_assumed_cost":round(entry,2),
            "stress_entry_cost":round(stressed,2),"full_premium_at_risk":round(entry,2),"assumed_fee":fees,
            "assumed_slip_per_share":SLIP_PER_SHARE,"calibrated":False,"execution_authorized":False}

class ScenarioMonitor:
    def __init__(self,root,view,provider=None,market_reader=None,calendar_functions=None):
        self.root=Path(root);self.view=view;self.provider=provider or read_history;self.market_reader=market_reader
        self.calendar_functions=calendar_functions;self.cache=OrderedDict();self.lock=threading.Lock();self.settle_attempts={}
        self.retry={}
        self.latest={"status":"WAITING_FOR_SCENARIO_CYCLE","rows":[],"decision":"PASS","execution_authorized":False}
    def functions(self):
        if self.calendar_functions:return self.calendar_functions
        from ameiva_integrity import session_bounds,session_class,calendar
        return session_bounds,session_class,lambda d:calendar().next_session(d.isoformat()).date()
    def history(self,symbol,at,bounds,*,force=False):
        c=self.cache.get(symbol)
        if c and not force and (at-c[0]).total_seconds()<1800:
            self.cache.move_to_end(symbol);return c[1]
        if symbol in self.retry and at<self.retry[symbol]:raise ValueError("history retry pending")
        self.retry[symbol]=at+timedelta(minutes=3)
        frame=self.provider(symbol);h=normalize_history(frame,at,bounds)
        if not h:raise ValueError("historical vendor bars unavailable")
        self.retry.pop(symbol,None)
        self.cache[symbol]=(at,h);self.cache.move_to_end(symbol)
        while len(self.cache)>MAX_HISTORY:self.cache.popitem(last=False)
        return h
    def publish(self,result):
        with self.lock:self.latest=result
        return {k:v for k,v in result.items() if k not in ("rows","scanned_contracts")}
    def snapshot(self,at):
        with self.lock:
            d=dict(self.latest);rows=[dict(r) for r in d.get("rows",[])]
        # Never display a prior-cycle candidate as a current opportunity; raw books can be stale between jobs.
        try:age=(at-stamp(d["asof"])).total_seconds()
        except (KeyError,ValueError,TypeError):age=float("inf")
        if "asof" not in d:return d
        _,session,_=self.functions()
        active={r["code"]:r for r in self.view.snapshot(at,session(at)=="REGULAR").get("rows",[]) if r.get("recent_receipt")}
        for r in rows:
            q=active.get(r["contract_id"])
            try:
                spot_age=(at-stamp(r["spot_bar_end_at"])).total_seconds()
                r["still_matches_book"]=bool(0<=age<20 and 0<=spot_age<90 and q and q["bid"]==r["bid"] and q["ask"]==r["ask"]
                                             and q.get("underlying")==r["underlying"] and q.get("capture_id")==r.get("capture_id"))
            except (ValueError,TypeError,KeyError):
                r["still_matches_book"]=False
            if not r["still_matches_book"]:r["scenario_status"]="HISTORICAL_SCENARIO"
        d["rows"]=rows;d["recent_matching_rows"]=sum(r["still_matches_book"] for r in rows)
        if not 0<=age<20:d["status"]="STALE_SCENARIO_SNAPSHOT"
        return d
    def journal(self,rows,bucket):
        if shutil.disk_usage(self.root).free<MIN_FREE:return 0
        with sqlite3.connect(self.root/"ameiva_scenarios_r28.sqlite3",timeout=2) as db:
            db.execute("CREATE TABLE IF NOT EXISTS cases (id TEXT PRIMARY KEY, symbol TEXT NOT NULL, target TEXT NOT NULL, payload TEXT NOT NULL, outcome TEXT)")
            n=0
            for r in rows:
                key=r["contract_id"]+"|"+bucket
                n+=db.execute("INSERT OR IGNORE INTO cases(id,symbol,target,payload) VALUES (?,?,?,?)",(key,r["underlying"],r["expiry"],json.dumps(r,allow_nan=False))).rowcount
            return n
    def settle(self,at,bounds):
        path=self.root/"ameiva_scenarios_r28.sqlite3"
        if not path.exists() or shutil.disk_usage(self.root).free<MIN_FREE:return 0
        with sqlite3.connect(path,timeout=2) as db:
            rows=db.execute("SELECT id,symbol,target,payload FROM cases WHERE outcome IS NULL AND target<=? ORDER BY target LIMIT 500",(at.astimezone(ET).date().isoformat(),)).fetchall()
        n=0;requests=0;outcomes=[]
        for key,symbol,target,raw in rows:
            day=date.fromisoformat(target);b=bounds(day)
            if not b or at<=b[1]+timedelta(minutes=15):continue
            endpoint=b[1]-timedelta(minutes=5)
            cached=self.cache.get(symbol)
            if not cached or endpoint not in cached[1].get(day,{}):
                previous=self.settle_attempts.get(symbol)
                if requests<1 and (not previous or (at-previous).total_seconds()>=300):
                    self.settle_attempts[symbol]=at;requests+=1
                    try:self.history(symbol,at,bounds,force=True)
                    except Exception:pass
                cached=self.cache.get(symbol)
                if not cached:continue
            try:
                close=cached[1][day][endpoint][1];r=json.loads(raw)
                if not finite(close) or close<=0:continue
                value=100*max(close-r["strike"] if r["side"]=="CALL" else r["strike"]-close,0)
                out={"underlying_close_proxy":close,"proxy_pnl_after_assumed_cost":round(value-r["premium_and_assumed_cost"],2),"observed_at":at.isoformat(),"verified_fill":False,"independent_settlement_verified":False}
                outcomes.append((json.dumps(out,allow_nan=False),key))
            except (ValueError,KeyError,TypeError):continue
        with sqlite3.connect(path,timeout=2) as db:
            for out,key in outcomes:n+=db.execute("UPDATE cases SET outcome=? WHERE id=? AND outcome IS NULL",(out,key)).rowcount
        return n
    def journal_counts(self):
        path=self.root/"ameiva_scenarios_r28.sqlite3"
        if not path.exists():return {"frozen":0,"resolved_close_proxies":0}
        with sqlite3.connect(path,timeout=2) as db:
            n,settled=db.execute("SELECT count(*),count(outcome) FROM cases").fetchone()
            return {"frozen":n,"resolved_close_proxies":settled}
    def cycle(self,at=None):
        at=at or datetime.now(timezone.utc);bounds,session,next_day=self.functions()
        base={"asof":at.isoformat(),"status":"WAITING_FOR_RECENT_OPTION_BOOKS","decision":"PASS","execution_authorized":False,
              "verified_ev":False,"model":"HISTORICAL_UNDERLYING_CLOSE_PROXY","rows":[],"rejections":{}}
        # Resolve using previously fetched real vendor history; unresolved cases remain visible, not deleted.
        try:
            base["proxy_resolved_this_cycle"]=self.settle(at,bounds);base["journal_counts"]=self.journal_counts()
        except (sqlite3.Error,OSError):base["journal_error"]="PROXY_SETTLEMENT_UNAVAILABLE"
        if session(at)!="REGULAR":return self.publish(dict(base,status="OUTSIDE_REGULAR_SESSION"))
        view=self.view.snapshot(at,True);metadata=view.get("discovery",{}).get("contracts",{})
        symbols=sorted({r.get("underlying") for r in view.get("rows",[]) if r.get("underlying") and r.get("recent_receipt")})
        if not symbols:return self.publish(base)
        # Pre-fetch bounded history, then take a NEW live snapshot/time before computing any scenario.
        history={}
        for sym in symbols[:2]:
            try:history[sym]=self.history(sym,at,bounds)
            except Exception:base["rejections"][sym]="VENDOR_HISTORY_UNAVAILABLE"
        at=datetime.now(timezone.utc);base["asof"]=at.isoformat()
        if session(at)!="REGULAR":return self.publish(dict(base,status="OUTSIDE_REGULAR_SESSION"))
        view=self.view.snapshot(at,True);metadata=view.get("discovery",{}).get("contracts",{})
        if self.market_reader is None:
            from noesis_workspace import local_market
            reader=local_market
        else:reader=self.market_reader
        m=reader(self.root,at).get("rows",[]);counts=Counter(r.get("ticker") for r in m);stocks={r["ticker"]:r for r in m if counts[r.get("ticker")]==1 and r.get("fresh") is True and r.get("session_class")=="REGULAR"}
        day=at.astimezone(ET).date();b=bounds(day)
        if not b or (b[1]-b[0]).total_seconds()!=23400:return self.publish(dict(base,status="UNSUPPORTED_SHORT_SESSION"))
        groups={}
        for q in view.get("rows",[]):
            cid=q.get("code");sym=q.get("underlying");meta=metadata.get(cid);r=stocks.get(sym)
            problem = ("NO_RECENT_PUSH" if not q.get("recent_receipt") else
                       "MISSING_OR_MISMATCHED_IDENTITY" if not meta or meta.get("underlying")!=sym or not meta.get("identity_matched") else
                       "STANDARD_TERMS_UNAVAILABLE" if meta.get("scenario_multiplier")!=100 else
                       "NO_FRESH_STOCK" if not r else
                       "VENDOR_HISTORY_UNAVAILABLE" if sym not in history else None)
            if problem:
                base["rejections"][cid]=problem;continue
            try:
                exp=date.fromisoformat(meta["expiry"]);dte=0 if exp==day else 1 if exp==next_day(day) else None
                if dte is None:raise ValueError("unsupported expiry horizon")
                bend=stamp(r["bar_end_at"]);offset=int((bend-b[0]).total_seconds()//300)*5
                if not 0<=(at-bend).total_seconds()<=90 or not 20<=offset<=360:raise ValueError("stock time outside research window")
                k=(sym,dte,offset)
                if k not in groups:groups[k]=analogs(history[sym],at,offset,dte,r["momentum_15m_pct"],r["intraday_pct"],bounds,next_day)
                a,c=groups[k]
                if len(a)<MIN_SAMPLES:raise ValueError(f"Complete sessions {len(a)} of {MIN_SAMPLES}")
                if len(c)<MIN_CONDITIONAL:raise ValueError("Insufficient matched sessions or missing intraday inputs")
                output=scenario(r["price"],meta,q,a,c)
                if output is None:raise ValueError("insufficient analogs/liquidity/standard metadata")
                base["rows"].append(dict(output,contract_id=cid,capture_id=q.get("capture_id"),size_basis=meta.get("size_basis"),underlying=sym,side=meta["side"],strike=meta["strike"],expiry=meta["expiry"],
                    bid=q["bid"],ask=q["ask"],book_received_at=q["received_at"],spot=r["price"],spot_bar_end_at=bend.isoformat(),
                    decision_at=at.isoformat(),reported_iv=meta.get("reported_iv"),reported_iv_at=meta.get("snapshot_at"),
                    analog_days=[x["entry_day"] for x in c],underlying_direction_weight=round(sum(x["return"]>0 for x in c)/len(c),4),
                    underlying_return_p10=round(quantile([x["return"] for x in c],.1),6),underlying_return_p90=round(quantile([x["return"] for x in c],.9),6),
                    decision="PASS",quote_authenticated=False,settlement_proxy_only=True))
            except (ValueError,KeyError,TypeError,OverflowError) as exc:base["rejections"][cid]=str(exc)[:110]
        base["rows"].sort(key=lambda r:(r["scenario_status"]!="INVESTIGATE_UNVALIDATED",-r["stress_mean_pnl"]))
        base["status"]="UNVALIDATED_RESEARCH_SCENARIOS" if base["rows"] else "PASS_INSUFFICIENT_SCENARIO_EVIDENCE"
        try:
            base["journaled"]=self.journal(base["rows"],at.replace(minute=at.minute//5*5,second=0,microsecond=0).isoformat());base["journal_counts"]=self.journal_counts()
        except (OSError,sqlite3.Error):base["journal_error"]="RESEARCH_JOURNAL_UNAVAILABLE"
        return self.publish(base)
