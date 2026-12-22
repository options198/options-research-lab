import json, tempfile, unittest, os, sys, types
from datetime import datetime,timedelta
from pathlib import Path
from unittest.mock import patch,Mock
import astronaut_live_brain as a
import opend_coverage as o
from astronaut_recovery_r39 import ModelLock

T=datetime.fromisoformat("2026-12-21T12:52:05-05:00")
bounds=(T.replace(hour=9,minute=30),T.replace(hour=16,minute=0))
def samples(c):
    row=dict(code=c,last_price=100,data_date="2026-12-21",data_time="12:52:00")
    bars=[dict(code=c,time_key=(T.replace(minute=50,second=0)-timedelta(minutes=5*i)).isoformat(),
               open=100,high=102,low=99,close=100+i/100) for i in range(15,-1,-1)]
    pair=[c+"261224"+s+"100000" for s in "CP"]
    books={k:dict(code=k,Bid=[(1,5)],Ask=[(1.1,5)],svr_recv_time_bid=T.isoformat(),
                  svr_recv_time_ask=T.isoformat()) for k in pair}
    return row,bars,pair,books

class Live(unittest.TestCase):
    def test_pipeline(self):
        codes=o.universe()
        data=[dict(zip(codes,x)) for x in zip(*(samples(c) for c in codes))]
        books={k:v for part in data[3].values() for k,v in part.items()}
        calls=[]
        def transport(path,body,timeout):
            self.assertEqual(path,"/api/chat")
            obs=json.loads(body["messages"][1]["content"])["observations"]
            key=next(k for k in obs if k.startswith("bar_"))
            calls.append(key)
            self.assertIn("call",obs)
            self.assertIn("put",obs)
            self.assertIn("forecast",obs)
            self.assertEqual(body["model"],"qwen3:4b-instruct")
            msg=dict(interpretation="Offline fixture",countercase="Market reversal",missing_evidence="No calibration",sources=[key])
            return dict(done=True,message=dict(content=json.dumps(msg)))
        b=a.Brain(codes,lambda *args:a.run(*args,transport=transport))
        lines=["<section></section>"]*47
        with tempfile.TemporaryDirectory() as root,patch.object(a.llm,"_LOCK",ModelLock(Path(root))),patch.dict(os.environ,AMEIVA_ENABLE_LOCAL_LLM="1",AMEIVA_OLLAMA_MODEL="qwen3:4b-instruct"),patch.dict(sys.modules,ameiva_integrity=types.SimpleNamespace(session_bounds=lambda day:bounds)):
            report=b.update(*data[:3],books,T,lines)
            self.assertIn("Forecasts 47/47",report)
            for _ in codes:
                b.step(T)
            self.assertEqual(len(set(calls)),47)
            self.assertEqual(len(b.results),47)
            b.step(T+timedelta(seconds=20))
            self.assertEqual(len(calls),47)
            b.reset()
            self.assertFalse(b.results or b.pending)

    def test_gates(self):
        c="US.QQQ"
        row,bars,pair,books=samples(c)
        books[pair[0]]["svr_recv_time_bid"]=(T-timedelta(minutes=20)).isoformat()
        bars[-1]["close"]=102
        d=a.packet(c,row,bars,pair,books,T,bounds)
        self.assertNotIn("call",d)
        self.assertEqual(d["forecast"]["last_completed_close"],100.01)
        del bars[-3]
        self.assertIn("forecast_wait",a.packet(c,row,bars,pair,books,T,bounds))
        with self.assertRaises(ValueError):
            a.packet("US.SPY",row,bars,pair,books,T,bounds)
        with self.assertRaises(ValueError):
            a.packet(c,row,bars,pair,books,T+timedelta(seconds=16),bounds)

    def test_disconnect_during_inference(self):
        def disconnect(*args):
            b.reset()
            return dict(status="OK",decision="PASS",execution_authorized=False,market_inference=True,sources={"bar_QQQ":1},answer="old")
        b=a.Brain(["US.QQQ"],disconnect)
        b.pending["US.QQQ"]=(T,a.packet("US.QQQ",*samples("US.QQQ"),T,bounds),bounds[1])
        b.step(T)
        self.assertFalse(b.results)

    def test_monitor_stream(self):
        c="US.QQQ"
        row,bars,pair,books=samples(c)
        class Handler:
            def on_recv_rsp(self,data):
                return 0,data
        sdk=Mock(OrderBookHandlerBase=Handler)
        ctx=Mock()
        ctx.get_global_state.return_value=(0,{"qot_logined":True})
        def frame(rows):
            f=Mock()
            f.to_dict.return_value=rows
            return 0,f
        ctx.get_stock_quote.return_value=frame([row])
        ctx.get_option_chain.return_value=frame([dict(code=k,stock_owner=c,strike_price=100,strike_time="2026-12-24",suspension=False,option_type=s) for k,s in zip(pair,["CALL","PUT"])])
        ctx.get_cur_kline.return_value=frame(bars+[dict(bars[-1],time_key=(T+timedelta(minutes=3)).isoformat())])
        def sub(cs,kinds,subscribe_push):
            if subscribe_push:
                ctx.set_handler.call_args.args[0].on_recv_rsp(books[cs[0]])
            return 0,None
        ctx.subscribe.side_effect=sub
        ctx.get_order_book.side_effect=lambda k,num:(0,books[k])
        b=a.Brain([c])
        with patch.dict(sys.modules,ameiva_integrity=types.SimpleNamespace(session_bounds=lambda day:bounds)),patch.object(o,"OPTIONS",[]),patch.object(o,"now",return_value=T),patch.object(o,"publish") as pub,patch.object(o.time,"sleep",side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                o.monitor(ctx,sdk,11111,[c],b)
            self.assertIn("Forecasts 1/1",pub.call_args.args[0][0])
            self.assertIn("put",b.pending[c][1])
            self.assertIn("call",b.pending[c][1])

    def test_receipt_mismatch(self):
        data=a.packet("US.QQQ",*samples("US.QQQ"),T,bounds)
        with tempfile.TemporaryDirectory() as root,patch.object(a.llm,"_LOCK",ModelLock(Path(root))),patch.dict(os.environ,AMEIVA_ENABLE_LOCAL_LLM="1"),patch.object(a.llm,"request",return_value=dict(model="wrong",done=True,eval_count=1)):
            self.assertFalse(a.local_review(data,"REGULAR",T)["market_inference"])

    def test_live_receipts_all_symbols(self):
        class Clock(datetime):
            @classmethod
            def now(cls,tz=None):
                return T.astimezone(tz)
        codes=o.universe()
        b=a.Brain(codes)
        for c in codes:
            b.pending[c]=(T,a.packet(c,*samples(c),T,bounds),bounds[1])
        partial=False
        def reply(path,body,timeout):
            obs=json.loads(body["messages"][1]["content"])["observations"]
            refs=[next(iter(obs))] if partial else list(obs)
            msg=dict(interpretation="Offline test",countercase="Other outcome",missing_evidence="No calibration",sources=refs)
            return dict(done=True,model=body["model"],eval_count=33,message=dict(content=json.dumps(msg)))
        with tempfile.TemporaryDirectory() as root,patch.object(a.llm,"_LOCK",ModelLock(Path(root))),patch.dict(os.environ,AMEIVA_ENABLE_LOCAL_LLM="1",AMEIVA_OLLAMA_MODEL="qwen3:4b-instruct"),patch.object(a.llm,"request",side_effect=reply),patch.object(a,"datetime",Clock):
            for _ in codes:
                b.step(T)
            self.assertEqual(len(b.full),47)
            for c,r in b.full.items():
                self.assertTrue(a.required(c)<=set(r["cited"]))
                self.assertEqual(r["tokens"],33)
            b.full.clear()
            partial=True
            b.step(T)
            self.assertFalse(b.full)
            partial=False
            for _,data,_ in b.pending.values():
                data.pop("put")
            b.step(T)
            self.assertFalse(b.full)

    def test_reject_older_book(self):
        _,_,pair,books=samples("US.QQQ")
        c=pair[0]
        prev=books[c]
        o.accept_book(books,c,dict(prev,svr_recv_time_bid=(T-timedelta(seconds=5)).isoformat()),T)
        self.assertIs(books[c],prev)

    def test_historical_never_counts_as_live(self):
        def runner(data,session,stamp):
            self.assertEqual(session,"CLOSED_HISTORICAL_ONLY")
            return dict(market_inference=True,execution_authorized=False,decision="PASS",
                        sources=data,answer="Historical only",receipt={"tokens":12})
        codes=o.universe()
        b=a.Brain(codes,runner)
        b.daily={c[3:]:dict(date=T.date(),session="2026-12-18",analogs={}) for c in codes}
        b.phase="CLOSED"
        for c in codes:
            b.step(T)
        self.assertEqual(len(b.closed_reviews),47)
        self.assertFalse(b.full or b.results)

    def test_late_start(self):
        c="US.QQQ"
        b=a.Brain([c])
        row,bars,pair,books=samples(c)
        with patch.dict(sys.modules,ameiva_integrity=types.SimpleNamespace(session_bounds=lambda day:(bounds[0],T+timedelta(seconds=129)))):
            status=b.update({c:row},{c:bars},{c:pair},books,T,["</section>"])
            self.assertIn("UNDER_5_MIN_TO_CLOSE",status)
            self.assertEqual(b.pending[c][1]["forecast_wait"],"near session close")
            self.assertNotIn("forecast",b.pending[c][1])

    def test_reason_retained(self):
        b=a.Brain(["US.SPY"],lambda *args:dict(status="INFERENCE_FAILED",error="TimeoutError"))
        b.pending["US.SPY"]=(T,a.packet("US.SPY",*samples("US.SPY"),T,bounds),bounds[1])
        b.step(T)
        self.assertIn("TimeoutError",b.failures["US.SPY"])

    def test_overnight_restart_and_open(self):
        import astronaut_overnight as night
        def runner(data,session,stamp):
            key=next(iter(data))
            r=dict(inputs=data,cited=[key],model="qwen3:4b-instruct",tokens=45,input_hash="f"*64)
            return dict(receipt=r,market_inference=True,execution_authorized=False,decision="PASS",sources=data,answer="Historical only")
        codes=o.universe()
        with tempfile.TemporaryDirectory() as root:
            cp=night.Checkpoint("2026-12-21",Path(root))
            b=a.Brain(codes,runner)
            b.phase="CLOSED"
            b.checkpoint=cp
            for n in range(47):
                at=datetime.fromisoformat("2026-12-21T23:40:00-05:00")+timedelta(minutes=n)
                b.daily={c[3:]:dict(date=at.date(),session=cp.target,analogs={}) for c in codes}
                if n==21:
                    b=a.Brain(codes,runner)
                    b.phase="CLOSED"
                    b.checkpoint=cp
                    b.closed_reviews=cp.restore(codes)
                    self.assertEqual(len(b.closed_reviews),21)
                    b.daily={c[3:]:dict(date=at.date(),session=cp.target,analogs={}) for c in codes}
                b.step(at)
            self.assertEqual(len(cp.restore(codes)),47)
            self.assertFalse(night.Checkpoint("2026-12-22",Path(root)).restore(codes))
            opened=datetime.fromisoformat("2026-12-22T08:30:00-06:00")
            cal=types.SimpleNamespace(session_bounds=lambda day:(opened,opened+timedelta(hours=6.5)))
            with patch.dict(sys.modules,ameiva_integrity=cal):
                self.assertFalse(night.session(opened-timedelta(seconds=1)))
                self.assertTrue(night.session(opened))
                b.update({}, {}, {}, {},opened,["<section></section>"]*47)
                self.assertEqual(b.phase,"REGULAR")
                self.assertFalse(b.full or b.pending)
                self.assertEqual(len(b.closed_reviews),47)

    def test_reject_false_checkpoint(self):
        from astronaut_overnight import valid
        self.assertFalse(valid("US.QQQ",dict(session="2026-12-21",receipt={}),"2026-12-21"))

class DesktopVerification(unittest.TestCase):
    def test_isolated_research(self):
        def reply(path,body,timeout):
            msg=dict(interpretation="Mixed trend",countercase="Possible reversal",missing_evidence="Volume is missing",sources=["daily_TEST"])
            return dict(done=True,model=body["model"],eval_count=45,message=dict(content=json.dumps(msg)))
        b=a.Brain(o.universe())
        with tempfile.TemporaryDirectory() as root,patch.object(a.llm,"_LOCK",ModelLock(Path(root))),patch.dict(os.environ,AMEIVA_ENABLE_LOCAL_LLM="1",AMEIVA_OLLAMA_MODEL="qwen3:4b-instruct"),patch.object(a.llm,"request",side_effect=reply):
            self.assertTrue(b.research_check().startswith("PASS "))
            self.assertFalse(b.results or b.full or b.closed_reviews)
            with patch.object(a.llm,"request",return_value={"model":"other","done":True,"eval_count":1}):
                self.assertIn("UNVERIFIED",b.research_check())

    def test_stale_audit(self):
        import astronaut_desk as desk
        rows={c[3:]:{} for c in desk.CODES}
        audit=dict(worker_heartbeat=T.isoformat(),target_session="2026-12-18",symbols={})
        for c in desk.CODES:
            k="daily_"+c[3:]
            r=dict(inputs={k:dict(symbol=c,last_session="2026-12-18")},model=a.llm.DEFAULT_MODEL,tokens=35,cited=[k],input_hash="0"*64)
            audit["symbols"][c]=dict(historical=dict(session="2026-12-18",answer="Research",receipt=r))
        self.assertEqual(desk.diagnostics(audit,rows,"CLOSED",T)["count"],47)
        audit["symbols"]["US.SPY"]["historical"]["receipt"]["tokens"]=0
        self.assertEqual(desk.diagnostics(audit,rows,"CLOSED",T)["missing"],["SPY"])
        self.assertFalse(desk.diagnostics(audit,rows,"OFFLINE",T)["worker"])
        self.assertFalse(desk.diagnostics(audit,rows,"REGULAR",T)["count"])
        self.assertFalse(desk.diagnostics(audit,rows,"CLOSED",T+timedelta(minutes=9))["worker"])

    def test_recovery_clears_error(self):
        c="US.SPY"
        b=a.Brain([c],lambda *args:dict(market_inference=True,decision="PASS",execution_authorized=False,
               sources={"bar_SPY":1},answer="Recovered"))
        b.failures[c]="TimeoutError"
        b.pending[c]=(T,a.packet(c,*samples(c),T,bounds),bounds[1])
        b.step(T)
        self.assertNotIn(c,b.failures)
        self.assertEqual(b.attempts[c],"PARTIAL_REVIEW")

class RecoveryTests(unittest.TestCase):
    def test_busy_preserves_symbol(self):
        b=a.Brain(["US.SPY","US.QQQ"],lambda *args:dict(status="MODEL_BUSY"))
        b.phase="CLOSED"
        b.daily={"SPY":dict(date=T.date(),session="2026-12-18",analogs={})}
        b.step(T)
        self.assertEqual(b.cursor,0)
        self.assertFalse(b.failures or b.closed_reviews)
        self.assertIn("retrying US.SPY",b.status)

    def test_no_api_traffic_during_lock(self):
        with tempfile.TemporaryDirectory() as root,patch.object(a.llm,"_LOCK",ModelLock(Path(root))),patch.object(a.llm,"request") as req:
            self.assertTrue(a.llm._LOCK.acquire())
            try:
                self.assertEqual(a.Brain([]).model_state()["status"],"LOCAL_MODEL_BUSY")
                req.assert_not_called()
            finally:a.llm._LOCK.release()

    def test_transient_windows_lock(self):
        import astronaut_overnight as night
        replace=os.replace
        with tempfile.TemporaryDirectory() as root:
            dest=Path(root)/"report.json"
            dest.write_text("old")
            def retry(src,path):
                if swap.call_count<=2:raise PermissionError()
                replace(src,path)
            with patch.object(night.os,"replace",side_effect=retry) as swap:
                night.atomic_report(dest,dict(count=25))
            self.assertEqual(json.loads(dest.read_text())["count"],25)
            with patch.object(night.os,"replace",side_effect=PermissionError()),patch.object(night.time,"sleep"):
                with self.assertRaises(PermissionError):night.atomic_report(dest,dict(count=26))
            self.assertEqual(json.loads(dest.read_text())["count"],25)
            self.assertEqual(list(Path(root).iterdir()),[dest])

class Continuous(unittest.TestCase):
    def test_extended_separation(self):
        from astronaut_continuous import observation,archive,period
        def calendar(day):
            if day.weekday()<5:return tuple(x.replace(day=day.day) for x in bounds)
        for hr,slot in [(3,"overnight"),(8,"pre"),(12,None),(17,"after"),(21,"overnight")]:
            stamp=T.replace(hour=hr)
            self.assertEqual(period(stamp,calendar),slot)
            row=dict(data_date="2026-12-21",data_time=stamp.strftime("%H:%M:%S"),last_price=90)
            self.assertIsNone(observation(row,stamp,calendar))
            if not slot:continue
            row[slot+"_price"]=105
            v=observation(row,stamp,calendar)
            self.assertEqual(v["price"],105)
            self.assertIsNone(observation(row,stamp+timedelta(seconds=91),calendar))
            with tempfile.TemporaryDirectory() as root:
                archive(Path(root),{"US.SPY":v})
                archive(Path(root),{"US.SPY":v})
        self.assertIsNone(period(T.replace(day=26,hour=17),calendar))

    def test_week_quarter(self):
        from astronaut_continuous import cases
        bars=[dict(session=(T-timedelta(days=64-i)).date().isoformat(),close=100+i,high=101+i,low=99+i) for i in range(64)]
        self.assertEqual(cases(bars)["Weekly"]["bias"],"Bullish")
        self.assertEqual(cases(bars)["Quarterly"]["bull_above"],163)
        self.assertNotIn("Quarterly",cases(bars[-40:]))
        for i,b in enumerate(bars):b.update(close=200-i,high=201-i,low=199-i)
        self.assertEqual(cases(bars)["Quarterly"]["bias"],"Bearish")

    def test_desktop_selection(self):
        chain=[]
        for date,day in [("2026-12-21","21"),("2026-12-24","24")]:
            for side in ("CALL","PUT"):
                chain.append(dict(code="US.SPY2612"+day+side[0]+"100000",strike_time=date,option_type=side,strike_price=100,stock_owner="US.SPY",suspension=False))
        ctx=Mock()
        frame=Mock()
        frame.to_dict.return_value=chain
        ctx.get_option_chain.return_value=(0,frame)
        with patch.dict(os.environ,ASTRONAUT_DESKTOP_ONLY="1"):
            self.assertEqual(o.contracts(ctx,"US.SPY",100,T.date()),["US.SPY261224C100000","US.SPY261224P100000"])

    def test_fill_first_then_upgrade(self):
        calls=[]
        def runner(data,session,stamp):
            calls.append(next(iter(data)))
            return dict(market_inference=True,execution_authorized=False,decision="PASS",answer="Trend research",sources=data,receipt={"inputs":data})
        b=a.Brain(["US.AMD","US.MU"],runner)
        b.phase="CLOSED"
        b.daily={s:dict(date=T.date(),session="2026-12-18",analogs={},cases={"Weekly":{"bias":"Mixed"}}) for s in ("AMD","MU")}
        b.closed_reviews={"US.AMD":dict(session="2026-12-18",answer="prior")}
        for j in range(3):b.step(T)
        self.assertEqual(calls,["daily_MU","daily_AMD"])
        self.assertEqual(b.closed_reviews["US.AMD"]["original_review"]["answer"],"prior")

class OpeningBell(unittest.TestCase):
    def test_both_sides_before_bars(self):
        from astronaut_alerts import candidates
        at=T.replace(hour=9,minute=30,second=6)
        ts=at.isoformat()
        for sign,side in [(1,"call"),(-1,"put")]:
            q=dict(price=100+2*sign,provider_time=ts)
            opt=dict(contract="US.AMD261224"+side[0].upper()+"100000",bid=2,ask=2.05,bid_time=ts,ask_time=ts,
                     estimate=dict(samples=121,ev=40,days=2,cost=1),greeks=dict(asof=ts,delta=.5*sign,implied_volatility=40))
            row=dict(quote=q,review_session="2026-12-18",daily=[["2026-12-18"]],cases=dict(Weekly=dict(bias="Bullish" if sign==1 else "Bearish"),Quarterly=dict(bias="Mixed")),
                     premarket=dict(high=101,low=99,gap=sign,count=5,time=(at-timedelta(seconds=25)).isoformat()))
            row[side]=opt
            data=dict(phase="REGULAR",rows=dict(AMD=row,QQQ=dict(quote=q,close=100,daily=row["daily"])))
            self.assertEqual(candidates(data,at)[0]["side"],side)
            self.assertFalse(candidates(dict(data,phase="CLOSED"),at))
            for d,k,v in [(row,"review_session",None),(opt,"bid_time",(at-timedelta(seconds=8)).isoformat()),(row["premarket"],"count",1),
                          (row["premarket"],"time",(at-timedelta(minutes=5)).isoformat()),(opt,"bid",1),(opt["estimate"],"ev",0),(q,"price",100)]:
                with patch.dict(d,{k:v}):self.assertFalse(candidates(data,at),k)
            self.assertFalse(candidates(data,at+timedelta(hours=1)))

    def test_premarket_tape(self):
        from astronaut_continuous import archive,premarket
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            for minute,p in [(26,100),(27,101),(28,99),(29,100.5)]:
                archive(root,{"US.AMD":dict(session="pre",price=p,quote_time=T.replace(hour=9,minute=minute).isoformat())})
            at=T.replace(hour=9,minute=30)
            r=premarket(root,at)["US.AMD"]
            self.assertEqual((r["high"],r["low"],r["count"],r["last"]),(101,99,4,100.5))
            self.assertFalse(premarket(root,at+timedelta(days=1)))

    def test_metadata_only(self):
        ctx=Mock()
        f=Mock()
        f.to_dict.return_value=[dict(code="US.AMD261224"+s[0]+"100000",strike_price=100,strike_time="2026-12-24",stock_owner="US.AMD",
                                      suspension=False,option_type=s,bid=999,ask=999) for s in ("CALL","PUT")]
        ctx.get_option_chain.return_value=(0,f)
        with patch.dict(o.WARM,{},clear=True):
            for i in range(2):o.warm_chain(ctx,"US.AMD",T.date())
            ctx.get_option_chain.assert_called_once()
            self.assertNotIn("bid",o.WARM["US.AMD"][1][0])

    def test_morning_refresh_once(self):
        at=T.replace(hour=8)
        calls=[]
        def runner(data,session,stamp):
            calls.append(data)
            return dict(market_inference=True,execution_authorized=False,decision="PASS",answer="premarket",sources=data,receipt=dict(inputs=data))
        b=a.Brain(["US.AMD"],runner)
        b.phase="CLOSED"
        cases={"Weekly":dict(bias="Mixed")}
        b.daily={"AMD":dict(date=at.date(),session="2026-12-18",cases=cases,analogs={},pre=dict(time=at.isoformat(),last=102,prior_close=100))}
        b.closed_reviews={"US.AMD":dict(session="2026-12-18",receipt=dict(inputs=dict(daily_AMD=dict(trend_cases=cases))))}
        b.step(at)
        b.step(at)
        self.assertEqual(len(calls),1)
        self.assertEqual(calls[0]["daily_AMD"]["pre_observation"]["last"],102)
