import os,json,unittest
from datetime import datetime,timezone,timedelta
from unittest.mock import patch
from ameiva_ollama_r26 import ask,probe,status,DEFAULT_MODEL
import ameiva_ollama_r26 as ollama
from ameiva_moomoo_research_r26 import ResearchBooks
from ameiva_preflight_r26 import opra_config,moomoo,opra_sample

class Reasoning(unittest.TestCase):
    def setUp(self):
        self.env=patch.dict(os.environ,{"AMEIVA_ENABLE_LOCAL_LLM":"1","AMEIVA_OLLAMA_MODEL":DEFAULT_MODEL},clear=True);self.env.start()
        ollama._LAST.clear();self.payloads=[]
        self.local={"answer":"Deterministic evidence","symbols":["SPY"],"decision":"PASS","execution_authorized":False,"mode":"LOCAL_RESEARCH"}
    def tearDown(self):self.env.stop();ollama._LAST.clear()
    def transport(self,path,body,timeout):
        if path=="/api/tags":return {"models":[{"name":DEFAULT_MODEL}]}
        self.payloads.append(body)
        if "status" in body["format"]["properties"]:result={"status":"READY"}
        elif "topics" in body["format"]["properties"]:result={"topics":["market","moomoo_research"]}
        else:result={"thesis":"Conditional research","bull_case":"Strength if supported","bear_case":"Weakness if support fails","invalidation":"Contrary evidence","missing_evidence":"No OPRA","evidence_refs":["market","moomoo_research"]}
        return {"done":True,"message":{"content":json.dumps(result)}}
    def test_probe_and_actual_two_calls(self):
        self.assertEqual(status(self.transport)["status"],"MODEL_INSTALLED_UNTESTED")
        self.assertTrue(probe(self.transport)["inference_verified"])
        spy={"underlying":"SPY","code":"SPY_BOOK"}
        result=ask("SPY?",{"moomoo_research":{"rows":[spy,{"underlying":"QQQ","code":"QQQ_BOOK"}]}},self.local,lambda n,a,s:{"observed":True},self.transport)
        self.assertEqual(result["mode"],"LOCAL_OLLAMA_RESEARCH")
        self.assertEqual(result["decision"],"PASS")
        self.assertFalse(result["execution_authorized"])
        self.assertEqual(len(self.payloads),3)
        body=self.payloads[-1]["messages"][-1]["content"]
        self.assertIn("SPY_BOOK",body);self.assertNotIn("QQQ_BOOK",body)
        self.assertIn("Deterministic evidence",result["answer"])
    def test_missing_model_never_calls_chat(self):
        result=ask("SPY?",{},self.local,None,lambda *a:{"models":[]})
        self.assertEqual(result["llm_status"],"MODEL_NOT_INSTALLED")
        self.assertEqual(result["answer"],self.local["answer"])
    def test_invalid_plan_fails_closed(self):
        def invalid(path,body,timeout):
            if path=="/api/tags":return self.transport(path,body,timeout)
            return {"done":True,"message":{"content":"{\"topics\":[\"shell\"]}"}}
        result=ask("SPY?",{},self.local,None,invalid)
        self.assertTrue(result["llm_status"].startswith("LOCAL_INFERENCE_FAILED"))
        self.assertEqual(result["answer"],self.local["answer"])
    def test_disabled_never_calls_transport(self):
        os.environ["AMEIVA_ENABLE_LOCAL_LLM"]="0"
        self.assertEqual(probe(lambda *a:self.fail("network called"))["status"],"DISABLED")

class Books(unittest.TestCase):
    def test_valid_receipts_are_never_quotes(self):
        b=ResearchBooks();code="US.SPY261218C600000";b.start([code])
        at=datetime.now(timezone.utc);row={"code":code,"received_at":(at-timedelta(seconds=1)).isoformat(),"bid":1.2,"ask":1.3,"flags":[]}
        b.observe(row);b.observe(dict(row,bid=1.1,received_at=(at-timedelta(seconds=2)).isoformat()))
        r=b.snapshot(at,True)["rows"][0]
        self.assertEqual(r["bid"],1.2);self.assertEqual(r["underlying"],"SPY")
        self.assertTrue(r["recent_receipt"]);self.assertIsNone(r["exchange_quote_at"]);self.assertFalse(r["quote_metadata_valid"])
        self.assertFalse(b.snapshot(at+timedelta(seconds=20),True)["rows"][0]["recent_receipt"])
        self.assertFalse(b.snapshot(at,False)["rows"][0]["recent_receipt"])
        b.finish();self.assertFalse(b.snapshot(at,True)["rows"][0]["recent_receipt"])
    def test_bad_and_unknown_observations(self):
        b=ResearchBooks();b.start(["US.SPY261218C600000"]);at=datetime.now(timezone.utc)
        b.observe({"code":"UNKNOWN","received_at":at.isoformat()})
        b.observe({"code":"US.SPY261218C600000","received_at":(at+timedelta(days=1)).isoformat()})
        self.assertEqual(b.snapshot(at,True)["rows"],[])
    def test_bad_book_not_recent(self):
        b=ResearchBooks();code="US.SPY261218C600000";b.start([code]);at=datetime.now(timezone.utc)
        b.observe({"code":code,"received_at":at.isoformat(),"bid":2,"ask":1,"flags":[]})
        self.assertFalse(b.snapshot(at,True)["rows"][0]["recent_receipt"])

class Readiness(unittest.TestCase):
    def test_no_paid_feed(self):
        with patch.dict(os.environ,{},clear=True):
            s=opra_config();self.assertEqual(s["status"],"OPRA_PREPARED_NOT_ACTIVATED");self.assertFalse(s["entitlement_verified"])
        with patch.dict(os.environ,{"AMEIVA_ENABLE_OPTION_STREAM":"1","AMEIVA_OPTION_STREAM_FEED":"indicative"},clear=True):
            self.assertEqual(opra_config()["status"],"INDICATIVE_NOT_OPRA")
    def test_no_optin_no_opend(self):
        with patch.dict(os.environ,{},clear=True):
            self.assertEqual(moomoo(lambda:self.fail("connection attempted"))["status"],"OPT_IN_REQUIRED")
    def test_opra_probe_requires_all_flags(self):
        with patch.dict(os.environ,{},clear=True):
            self.assertEqual(opra_sample(lambda *a:self.fail("network called"))["status"],"OPRA_PREPARED_NOT_ACTIVATED")
    def test_opra_probe_explicit_feed(self):
        at=datetime(2026,12,18,15,tzinfo=timezone.utc)
        env={"AMEIVA_ENABLE_OPTION_STREAM":"1","AMEIVA_OPTION_STREAM_FEED":"opra","AMEIVA_OPTION_STREAM_EXISTING_RIGHTS":"1","AMEIVA_OPRA_COLLECTION_APPROVED":"1","AMEIVA_OPRA_PREFLIGHT_APPROVED":"1","APCA_API_KEY_ID":"mock","APCA_API_SECRET_KEY":"mock"}
        def transport(url,headers):
            self.assertIn("feed=opra",url);self.assertNotIn("indicative",url)
            return {"snapshots":{"SPY261218C00600000":{"latestQuote":{"t":(at-timedelta(seconds=1)).isoformat(),"bp":1,"ap":1.1,"bs":1,"as":1}}}}
        with patch.dict(os.environ,env,clear=True):
            r=opra_sample(transport,at)
        self.assertEqual(r["status"],"RECENT_REPORTED_OPRA_SAMPLE");self.assertFalse(r["entitlement_verified"])
        self.assertFalse(r["rows"][0]["independently_authenticated"])
    def test_preopen_book_is_not_verified(self):
        import pandas as pd
        class Context:
            closed=False
            def get_global_state(self):return 0,{"qot_logined":True,"market_us":"PRE_MARKET"}
            def get_option_chain(self,*a,**k):return 0,pd.DataFrame({"code":["US.SPY261218C600000"]})
            def subscribe(self,*a,**k):return 0,None
            def get_order_book(self,*a,**k):return 0,{"Bid":[(1,10)],"Ask":[(1.1,10)],"svr_recv_time_bid":"x","svr_recv_time_ask":"y"}
            def close(self):self.closed=True
        q=Context()
        with patch.dict(os.environ,{"AMEIVA_MOOMOO_EXISTING_RIGHTS":"1"},clear=True):
            r=moomoo(lambda:q,datetime(2026,12,18,12,tzinfo=timezone.utc),subtype="ORDER_BOOK")
        self.assertTrue(q.closed);self.assertEqual(r["status"],"BOOK_RETURNED_RESEARCH_ONLY")
        self.assertFalse(r["exchange_quote_verified"]);self.assertIsNone(r["book"]["exchange_quote_at"])

if __name__=="__main__":unittest.main()
