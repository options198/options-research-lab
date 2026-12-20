import os,tempfile,unittest
from datetime import datetime,timezone,timedelta
from unittest.mock import patch
from pathlib import Path
import pandas as pd
from astronaut_research_cache import normalize,cycle,read,expected,model_inputs,context,model_cycle,cached_chart
from astronaut_indicative import normalize as normalize_options,cycle as options_cycle,bar_rows
from setup_ameiva import choose_local_qwen
from ameiva_integrity import calendar

AT=datetime(2026,12,18,23,30,tzinfo=timezone.utc)
def sessions():
    return [str(x.date()) for x in calendar().sessions_in_range("2025-05-01","2026-12-18")]
def frame():
    d=sessions()
    n=len(d)
    return pd.DataFrame({"Open":[100+i for i in range(n)],"High":[103+i for i in range(n)],"Low":[99+i for i in range(n)],
                         "Close":[102+i for i in range(n)],"Adj Close":[51+i/2 for i in range(n)],"Volume":[10000]*n},index=pd.to_datetime(d))
class Ticker:
    hist=0
    def __init__(self,s):self.s=s
    def history(self,**kw):
        Ticker.hist+=1
        return frame()
    def get_news(self,**kw):
        return [{"title":"SPY example headline","providerPublishTime":int((AT-timedelta(hours=1)).timestamp()),"publisher":"Example","link":"https://example.com/news"}]
class ZeroCost(unittest.TestCase):
    def test_no_future_or_gap(self):
        f=frame()
        rows=normalize(f,AT)
        self.assertEqual(rows[-1]["session"],expected(AT))
        self.assertEqual(rows[-1]["raw_close"],rows[-1]["close"]*2)
        self.assertGreater(len(rows),252)
        self.assertEqual(len(normalize(f.drop(f.index[-3]),AT)),2)
        self.assertLess(normalize(f,AT-timedelta(hours=5))[-1]["session"],expected(AT))
    def test_partial_and_cached(self):
        with tempfile.TemporaryDirectory() as tmp:
            result=cycle(tmp,provider=Ticker,clock=lambda:AT,batch=2)
            self.assertEqual(result["covered"],2)
            result=read(tmp,AT)
            self.assertEqual(result["current_completed_count"],2)
            spy=next(r for r in result["rows"] if r["symbol"]=="SPY")
            self.assertIsNotNone(spy["returns_pct"]["252"])
            self.assertEqual(spy["decision"],"PASS")
            self.assertIn("SPY",context(tmp,AT,{})["symbols"])
            chart=cached_chart(tmp,"SPY","1Y",AT)
            self.assertEqual(len(chart["bars"]),253)
            self.assertEqual(chart["bars"][-1]["close"],spy["raw_close"])
            data=model_inputs(result,{"rows":[]},{},"SPY")
            self.assertIn("daily_SPY",data)
            self.assertNotIn("bar_SPY",data)
            def runner(data,session,at):
                return {"status":"LOCAL_RESEARCH_BRIEF","model":"qwen","asof":at.isoformat(),"session":session,
                        "answer":"Actual source-bound test", "sources":{"daily_SPY":data["daily_SPY"]},
                        "market_inference":True,"decision":"PASS","execution_authorized":False}
            self.assertTrue(model_cycle(tmp,{"rows":[]},{},"AFTER_HOURS",AT,runner=runner)["market_inference"])
    def test_vendor_failure_no_synthetic_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            def busy(s):raise RuntimeError("network")
            r=cycle(tmp,provider=busy,clock=lambda:AT,batch=1)
            self.assertEqual(r["covered"],0)
            self.assertIn("SPY",r["failures"])
    def test_indicative_not_exchange_quote(self):
        q={"latestQuote":{"t":AT.isoformat(),"bp":1,"ap":2,"bs":1,"as":2}}
        quoted={"snapshots":{"SPY270115C00700000":q}}
        rows=normalize_options("SPY",quoted,AT)
        self.assertEqual(len(rows),1);self.assertIsNone(rows[0]["quote_at"]);self.assertFalse(rows[0]["metadata_valid"])
        self.assertEqual(normalize_options("QQQ",quoted,AT),[])
        with patch.dict(os.environ,{"APCA_API_KEY_ID":"","APCA_API_SECRET_KEY":""}):
            self.assertEqual(options_cycle(".", "SPY",AT)["status"],"OPTIONAL_FREE_ALPACA_CREDENTIALS_NOT_CONFIGURED")
    def test_delayed_historical_option_bars(self):
        cid="SPY270115C00700000"
        bar={"t":(AT-timedelta(hours=2)).isoformat(),"o":1,"h":2,"l":.5,"c":1.5,"v":20}
        data={"bars":{cid:[bar,dict(bar,t=AT.isoformat())],"TSLA270115C00700000":[bar]}}
        rows=bar_rows([cid],data,AT)
        self.assertEqual(len(rows),1)
        self.assertFalse(rows[0]["bid_ask_available"])
        self.assertFalse(rows[0]["execution_authorized"])
    def test_no_model_download(self):
        self.assertEqual(choose_local_qwen({},lambda:{"models":[{"name":"other:latest"},{"name":"qwen3:4b"},{"name":"qwen3:cloud"}]}),"qwen3:4b")
        self.assertEqual(choose_local_qwen({"AMEIVA_OLLAMA_MODEL":"qwen2.5:7b"},lambda:{}),"qwen2.5:7b")
if __name__=="__main__":unittest.main()
