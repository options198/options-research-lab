"""Single pending observation per ticker. Qwen reviews research, never routes orders."""
from datetime import datetime,timedelta,timezone
from pathlib import Path
import json, html, math, os, threading, time, subprocess
from astronaut_opend import NY, age, book, price
from astronaut_brief_r33 import run, llm
from quant_alpha_library import causal_trend


def forecast(rows, code, stamp, value, opened, closed):
    # Wait for a subsequent bar AND a full interval, regardless of vendor labelling.
    series=[]
    previous=None
    for row in rows:
        if row["code"]!=code:
            raise ValueError("wrong ticker")
        t=datetime.fromisoformat(row["time_key"])
        if not t.tzinfo:
            t=t.replace(tzinfo=NY)
        if t<opened or t>stamp:
            continue
        if previous is not None:
            if t<=previous:
                raise ValueError("unordered candles")
            if t-previous!=timedelta(minutes=5):
                series.clear()
        previous=t
        o,h,l,c=[price(row[k]) for k in ("open","high","low","close")]
        if not l<=min(o,c)<=max(o,c)<=h:
            raise ValueError("invalid candle")
        series.append((t,c))
    if not series or (stamp-series[-1][0]).total_seconds()>360:
        raise ValueError("waiting for recent 5m bars")
    bars=[dict(end_at=t+timedelta(minutes=5),available_at=stamp,close=c)
          for t,c in series[:-1] if t+timedelta(minutes=5)<=stamp]
    if len(bars)<12:
        raise ValueError("need 12 contiguous completed bars")
    trend=causal_trend(bars,stamp,window=8,fast=2,slow=5)
    closes=[b["close"] for b in bars[-25:]]
    returns=[math.log(b/a) for a,b in zip(closes,closes[1:])]
    variance=returns[0]**2
    for r in returns[1:]:
        variance=.94*variance+.06*r*r
    bands={}
    for minutes in (5,15,30):
        if stamp+timedelta(minutes=minutes)<=closed:
            move=math.sqrt(variance*minutes/5)
            bands[str(minutes)]=[round(value*math.exp(-move),3),round(value*math.exp(move),3)]
    if not bands:
        raise ValueError("near session close")
    return dict(ewma_sigma_ranges_by_minutes=bands,trend_spread=trend["trend_spread"],
                chart=dict(latest_label=series[-1][0].isoformat(),completed_closes=closes[-6:]),
                last_completed_close=closes[-1],n_returns=len(returns),calibrated=False,
                method="Zero drift EWMA volatility scenarios, no directional probability or trade signal")


def packet(code,row,bars,pair,books,stamp,bounds):
    from opend_coverage import spot
    opened,closed=bounds
    if not opened<=stamp<closed or row["code"]!=code:
        raise ValueError("outside session or mismatched symbol")
    value,seconds=spot(row,stamp)
    data={"bar_"+code[3:]:dict(provider="OpenD",symbol=code,price=value,age_seconds=seconds,
                              provider_time=row["data_date"]+" "+row["data_time"])}
    try:
        data["forecast"]=forecast(bars,code,stamp,value,opened,closed)
        data["chart"]=data["forecast"].pop("chart")
    except (ValueError,KeyError,TypeError,OverflowError) as exc:
        data["forecast_wait"]=str(exc)[:80]
    for side,contract in zip(("call","put"),pair):
        import re
        if not re.fullmatch(re.escape(code)+r"[0-9]{6}"+side[0].upper()+r"[0-9]+",contract):
            continue
        try:
            item=books[contract]
            if book(item,contract,stamp).startswith("bid $"):
                data[side]=dict(contract=contract,bid=float(item["Bid"][0][0]),ask=float(item["Ask"][0][0]),
                                bid_time=item["svr_recv_time_bid"],ask_time=item["svr_recv_time_ask"])
        except (TypeError,KeyError,IndexError,ValueError,OverflowError):
            continue
    return data


def fresh(data,at):
    for k,v in data.items():
        if k=="chart" and age(v["latest_label"],at)>360:
            return False
        if k.startswith("bar_"):
            if age(v["provider_time"],at)>15:
                return False
        if k in ("call","put") and max(age(v[f],at) for f in ("bid_time","ask_time"))>15:
            return False
    return True


def required(code):
    return {"bar_"+code[3:],"chart","forecast","call","put"}


def local_review(data,session,stamp):
    receipt={}
    def checked(path,body,timeout):
        sent=datetime.now(timezone.utc)
        if not fresh(data,sent):
            raise ValueError("expired inputs")
        body["messages"][0]["content"]+=" Discuss the supplied chart closes, experimental ranges and both spreads when present. Include every available bar, chart, forecast, call and put key in sources."
        body["options"].update(num_ctx=4096,num_predict=320)
        body["messages"][0]["content"]+=" Limit each field to one short sentence. For closed sessions discuss historical evidence. If pre_observation is supplied compare that timestamped premarket observation with prior_close, never claim a live regular quote. Where trend_cases exist, contrast weekly and quarterly bias, bullish and bearish thresholds and invalidation."
        try:
            result=llm.request(path,body,180)
        except llm.HTTPError as exc:
            if exc.code!=400:raise
            if not fresh(data,datetime.now(timezone.utc)):raise ValueError("expired retry")
            body["messages"][0]["content"]+=" Return JSON matching "+json.dumps(body["format"])
            body["format"]="json"
            body.pop("think",None)
            result=llm.request(path,body,180)
        if (result.get("model")!=llm.model() or result.get("eval_count",0)<=0
                or result.get("done") is not True):
            raise ValueError("missing local generation receipt")
        receipt.update(sent=sent.isoformat(),tokens=result["eval_count"],model=result["model"])
        return result
    result=run(data,session,stamp,transport=checked)
    if result.get("market_inference") and receipt:
        result["receipt"]=dict(receipt,completed=result["completed"],input_hash=result["input_hash"],
                               cited=list(result["sources"]),inputs=data)
    return result


class Brain:
    def __init__(self,codes,runner=local_review):
        self.codes=codes
        self.runner=runner
        self.pending={}
        self.results={}
        self.full={}
        self.attempts={}
        self.status="Waiting for fresh prices"
        self.probe="checking Ollama"
        self.smoke="waiting"
        self.generated=None
        self.heartbeat=None
        self.cursor=0
        self.rounds=0
        self.generation=0
        self.daily={}
        self.daily_status="pending"
        self.closed_reviews={}
        self.checkpoint=None
        self.phase="STARTING"
        self.failures={}
        self.worker=threading.Thread(target=self.loop,daemon=True)

    def reset(self):
        self.generation+=1
        self.pending={}
        self.results={}
        self.full={}
        self.attempts={}

    def historical(self,at):
        day=at.astimezone(NY).date()
        gen=self.generation
        for j in range(len(self.codes)):
            i=(self.cursor+j)%len(self.codes)
            c=self.codes[i]
            d=self.daily.get(c[3:])
            key="daily_"+c[3:]
            if not d or d["date"]!=day:continue
            pre=d.get("pre")
            if pre and (age(pre["time"],at)>180 or at.astimezone(NY).strftime("%H:%M")>="09:25"):pre=None
            old=self.closed_reviews.get(c,{})
            upgrade=old.get("session")==d["session"]
            if upgrade:
                prior=old.get("receipt",{}).get("inputs",{}).get(key,{}).get("trend_cases",{})
                reviewed=old.get("receipt",{}).get("inputs",{}).get(key,{}).get("pre_observation") or {}
                refresh_pre=pre and reviewed.get("time","")[:10]!=day.isoformat()
                if len(self.closed_reviews)<len(self.codes) or not d.get("cases") or (prior==d["cases"] and not refresh_pre):continue
            cp=self.checkpoint
            self.status=("Premarket review " if pre else "Trend case refresh " if upgrade else "Historical review ")+c
            result=self.runner({key:dict(symbol=c,last_session=d["session"],historical_analogs=d["analogs"],trend_cases=d.get("cases",{}),pre_observation=pre)},
                               "CLOSED_HISTORICAL_ONLY",at)
            if self.generation!=gen or self.phase!="CLOSED" or cp is not self.checkpoint:
                return
            if result.get("status")=="MODEL_BUSY":
                self.cursor=i
                self.status="Waiting for model lock, retrying "+c
                return
            self.cursor=(i+1)%len(self.codes)
            if result.get("status")=="INFERENCE_FAILED":llm.remember(False)
            if (result.get("market_inference") is True and result.get("execution_authorized") is False
                and result.get("decision")=="PASS" and key in result.get("sources",{}) and result.get("receipt")):
                entry=dict(session=d["session"],reviewed=at.isoformat(),answer=result["answer"],
                                            receipt=result["receipt"])
                if upgrade:entry["original_review"]=old.get("original_review",old)
                updated={**self.closed_reviews,c:entry}
                if cp:
                    from astronaut_overnight import valid
                    if not valid(c,entry,cp.target):
                        self.failures[c]="INVALID_CHECKPOINT_RECEIPT"
                        return
                    cp.save(updated)
                self.generated=entry["receipt"].get("completed")
                self.closed_reviews=updated
                self.failures.pop(c,None)
                self.status="Historical review complete "+c
            else:
                self.status=result.get("status","FAILED")+" "+result.get("error","")+" "+c
                self.failures[c]=self.status
            return
        self.status="Historical research complete or waiting for eligible daily models"

    def step(self,at):
        if self.phase=="CLOSED":
            return self.historical(at)
        gen=self.generation
        pending=self.pending
        order=[(self.cursor+j)%len(self.codes) for j in range(len(self.codes))]
        def priority(i):
            c=self.codes[i]
            complete=c in pending and required(c)<=pending[c][1].keys() and fresh(pending[c][1],at)
            return (0 if complete and c not in self.full else 1 if c not in self.results else 2)
        self.rounds+=1
        for i in (order if self.rounds%4==0 else sorted(order,key=priority)):
            code=self.codes[i]
            if code not in pending:
                continue
            stamp,data,close=pending[code]
            data={k:v for k,v in data.items() if k not in ("call","put") or fresh({k:v},at)}
            if at>=close or not fresh(data,at):
                continue
            daily=self.daily.get(code[3:])
            if daily and daily["date"]==at.astimezone(NY).date():
                data=dict(data,historical_daily_analogs=daily["analogs"],trend_cases=daily.get("cases",{}))
            self.status="Reviewing "+code
            result=self.runner(data,"REGULAR",stamp)
            if self.generation!=gen:
                return
            status=result.get("status","NO_RESULT")
            if status=="INFERENCE_FAILED":llm.remember(False)
            if result.get("error"):
                status+=" "+str(result["error"])
                self.failures[code]=status
            self.status=status+" "+code
            if status!="MODEL_BUSY":
                self.cursor=(i+1)%len(self.codes)
            if (result.get("market_inference") is True and result.get("decision")=="PASS"
                    and result.get("execution_authorized") is False and "bar_"+code[3:] in result.get("sources",{})):
                self.failures.pop(code,None)
                self.generated=(result.get("receipt") or {}).get("completed")
                self.results[code]=(stamp,result["answer"])
                receipt=result.get("receipt")
                if receipt and required(code)<=data.keys() and required(code)<=result["sources"].keys():
                    self.full[code]=receipt
                    status="FULL_REVIEW"
                else:
                    status="PARTIAL_REVIEW"
            self.attempts[code]=status
            return
        self.status="Waiting for fresh regular-session data"

    def research_check(self):
        # Isolated synthetic observation. Never added to the ticker queue or checkpoints.
        key="daily_TEST"
        result=self.runner({key:dict(symbol="US.TEST",synthetic=True,returns_pct={"5":1,"20":-2})},
                           "CLOSED_HISTORICAL_ONLY",datetime.now(timezone.utc))
        r=result.get("receipt") or {}
        if (result.get("market_inference") is True and result.get("execution_authorized") is False
            and result.get("decision")=="PASS" and r.get("model")==llm.DEFAULT_MODEL
            and key in r.get("cited",[]) and r.get("tokens",0)>0 and result.get("answer")):
            return "PASS "+r["model"]+" "+str(r["tokens"])+" tokens"
        return "UNVERIFIED "+result.get("status","no result")+" "+result.get("error","")

    def model_state(self):
        # A chat or a separate research job may own the shared CPU model.
        # Avoid querying the server while another client holds the generation lock.
        if not llm._LOCK.acquire(blocking=False):
            return {"status":"LOCAL_MODEL_BUSY"}
        try:
            return llm.status()
        finally:
            llm._LOCK.release()

    def loop(self):
        os.environ["AMEIVA_ENABLE_LOCAL_LLM"]="1"
        os.environ["AMEIVA_OLLAMA_MODEL"]="qwen3:4b-instruct"
        next_start=0
        child=None
        next_smoke=0
        next_check=0
        busy_since=None
        while True:
            try:
                self.heartbeat=datetime.now(timezone.utc).isoformat()
                report=self.model_state()
                state=report["status"]
                if state=="LOCAL_MODEL_BUSY":
                    if busy_since is None:busy_since=time.monotonic()
                    self.probe="Waiting for shared Qwen lock"
                    self.status="Queue preserved, waiting %ds"%(time.monotonic()-busy_since)
                    time.sleep(5)
                    continue
                busy_since=None
                if state=="INFERENCE_VALIDATED" and time.monotonic()>=next_check:
                    llm.remember(False)
                    state="MODEL_INSTALLED_UNTESTED"
                if state=="OLLAMA_UNAVAILABLE" and report.get("error") in ("TimeoutError","URLError"):
                    import socket
                    port=int(os.getenv("ASTRONAUT_LOCAL_PORT","11434"))
                    with socket.socket() as sock:
                        sock.settimeout(2)
                        if sock.connect_ex(("127.0.0.1",port))==0:
                            llm.remember(False)
                            self.probe="Ollama listening, API unresponsive"
                            self.status="Queue preserved, retrying API in 15s"
                            time.sleep(15)
                            continue
                if state=="OLLAMA_UNAVAILABLE" and report.get("error")=="URLError" and time.monotonic()>=next_start and (child is None or child.poll() is not None):
                    next_start=time.monotonic()+90
                    llm.remember(False)
                    import shutil
                    exe=Path(shutil.which("ollama.exe") or Path(os.environ.get("LOCALAPPDATA",""))/"Programs"/"Ollama"/"ollama.exe")
                    if exe.is_file():
                        child=subprocess.Popen([str(exe),"serve"],env=dict(os.environ,OLLAMA_HOST="127.0.0.1:"+os.getenv("ASTRONAUT_LOCAL_PORT","11434"),OLLAMA_NUM_PARALLEL="1",OLLAMA_MAX_LOADED_MODELS="1"),
                                         stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                if state in ("OLLAMA_UNAVAILABLE","MODEL_NOT_INSTALLED"):
                    llm.remember(False)
                    self.probe=state
                    self.status=state+" "+report.get("error","")
                    time.sleep(15)
                    continue
                if state=="MODEL_INSTALLED_UNTESTED":
                    self.probe="testing inference"
                    probe=llm.probe()
                    self.probe=probe["status"]
                    self.status=self.probe+" "+probe.get("error","")
                    if self.probe!="INFERENCE_VALIDATED":
                        time.sleep(10)
                        continue
                    next_check=time.monotonic()+300
                self.probe="local inference verified"
                if os.getenv("ASTRONAUT_DESKTOP_ONLY")=="1" and time.monotonic()>=next_smoke and not self.smoke.startswith("PASS "):
                    self.smoke="running"
                    self.status="Testing Qwen research pipeline"
                    next_smoke=time.monotonic()+600
                    self.smoke=self.research_check()
                    print("Qwen research self-test (synthetic):",self.smoke,flush=True)
                    self.heartbeat=datetime.now(timezone.utc).isoformat()
                before=self.generated
                self.step(datetime.now(timezone.utc))
                if self.generated and self.generated!=before:
                    next_check=time.monotonic()+300
                if self.status.startswith("INFERENCE_FAILED"):
                    self.probe="review failed, rechecking inference"
                if self.status.startswith("Historical research complete"):
                    time.sleep(6)
            except Exception as e:
                self.probe="review paused"
                self.status="Review paused "+type(e).__name__
            time.sleep(2)

    def update(self,rows,bars,pairs,books,stamp,lines):
        from ameiva_integrity import session_bounds
        bounds=session_bounds(stamp.astimezone(NY).date())
        phase="CLOSED" if not bounds or not bounds[0]<=stamp<bounds[1] else (
            "UNDER_5_MIN_TO_CLOSE" if stamp+timedelta(minutes=5)>bounds[1] else "REGULAR")
        if self.phase!=phase:
            if phase=="REGULAR":
                self.failures={}
                self.reset()
            self.phase=phase
        pending={}
        forecasts=0
        audit={}
        full=self.full.copy()
        for i,c in enumerate(self.codes):
            try:
                if not bounds:
                    raise ValueError("market closed")
                data=packet(c,rows[c],bars.get(c,[]),pairs.get(c,[]),books,stamp,bounds)
                pending[c]=(stamp,data,bounds[1])
                if "forecast" in data:
                    forecasts+=1
                    f=data["forecast"]
                    desc="Experimental volatility ranges "+", ".join(f"{m}m {a}–{b}" for m,(a,b) in f["ewma_sigma_ranges_by_minutes"].items())
                else:
                    desc="Forecast waiting: "+html.escape(data["forecast_wait"])
            except (ValueError,TypeError,KeyError,OverflowError):
                desc="Waiting for fresh regular-session quote"
            missing=sorted(required(c)-pending[c][1].keys()) if c in pending else ["fresh session quote"]
            history=self.closed_reviews.get(c) if phase=="CLOSED" else None
            if phase=="CLOSED":
                missing=[] if history else ["historical review"] if c[3:] in self.daily else ["daily model"]
                desc="Historical research"
            audit[c]=dict(phase=phase,daily_ready=c[3:] in self.daily,last_error=self.failures.get(c),historical=history,
                          reason=pending[c][1].get("forecast_wait") if c in pending else desc,missing_now=missing,last_attempt=("REVIEWED" if history else "QUEUED") if phase=="CLOSED" else self.attempts.get(c,"PENDING"),last_full=full.get(c))
            desc+="<br>"+("Current inputs missing: "+", ".join(missing) if missing else "Current inputs complete")
            if c in full:
                desc+=" · Full review sent "+html.escape(full[c]["sent"])
            if history:
                desc+="<p>Daily historical only · "+html.escape(str(history["session"]))+" · "+html.escape(history["answer"])+"</p>"
            review=self.results.get(c)
            if review:
                t,answer=review
                audit[c]["review"]=dict(asof=t.isoformat(),answer=answer)
                desc+=f"<p>Historical Qwen review · inputs {t.astimezone(NY):%m-%d %H:%M:%S} ET · PASS<br>{html.escape(answer)}</p>"
            lines[i]=lines[i].replace("</section>","<br>"+desc+"</section>")
        self.pending=pending
        if self.worker.is_alive():
            from astronaut_desk import capture
            try:capture(self,bars,stamp)
            except (ValueError,TypeError,OSError) as e:print("Snapshot failed",type(e).__name__)
            dest=Path.home()/"Astronaut-Verification.json"
            try:
                from astronaut_overnight import atomic_report
                atomic_report(dest,dict(asof=stamp.isoformat(),phase=phase,historical_only=len(self.closed_reviews),status=self.status,probe=self.probe,
                    full_since_connect=len(full),symbols=audit,worker_heartbeat=self.heartbeat,
                    last_generated_review=self.generated,daily_status=self.daily_status,
                    target_session=getattr(self.checkpoint,"target",None),reader_pid=os.getpid(),research_test=self.smoke))
            except (OSError,ValueError,TypeError) as exc:
                print("Audit write failed",type(exc).__name__,flush=True)
        if phase=="CLOSED":
            return (f"CLOSED | Daily models {self.daily_status} | Historical receipts {len(self.closed_reviews)}/{len(self.codes)}"
                    f" | {self.probe} | Last new review {self.generated or 'none this run'} | {self.status}")
        return f"{phase} | Historical only {len(self.closed_reviews)}/{len(self.codes)} | Full reviews since connect {len(full)}/{len(self.codes)} | Forecasts {forecasts}/{len(self.codes)} | Qwen reviewed since connect {len(self.results)}/{len(self.codes)} | {self.probe} | daily models {self.daily_status} | {self.status}"
