import json,os,tempfile,threading,unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo
from ameiva_live_capture_r27 import cycle,snapshot_spots,MIN_FREE_BYTES
from ameiva_moomoo_research_r26 import ResearchBooks
from ameiva_readiness_r27 import summarize
from ameiva_ollama_r26 import ask,DEFAULT_MODEL
import ameiva_ollama_r26 as ollama

CODE="US.SPY261218C600000"
OTHER="US.SPY261218P600000"
def order_book(code):
    return {"code":code,"Bid":[(1.0,10)],"Ask":[(1.1,10)],"svr_recv_time_bid":"provider","svr_recv_time_ask":"provider"}

class Capture(unittest.TestCase):
    def test_partial_subscription_and_poll_label(self):
        class Handler:
            def on_recv_rsp(self,rsp):return rsp
        class Context:
            def __init__(self):self.closed=False;self.h=None
            def get_global_state(self):return 0,{"qot_logined":True}
            def set_handler(self,h):self.h=h
            def subscribe(self,codes,types,**kwargs):
                self.assert_kwargs=kwargs
                if codes[0]==CODE:
                    self.h.on_recv_rsp((0,order_book(CODE)))
                    return 0,None
                return 1,"denied"
            def get_order_book(self,code,num):return 0,order_book(code)
            def close(self):self.closed=True
        q=Context();view=ResearchBooks()
        with tempfile.TemporaryDirectory() as root,patch.dict(os.environ,{"AMEIVA_MOOMOO_EXISTING_RIGHTS":"1"},clear=True):
            result=cycle(root,view,threading.Event(),context_factory=lambda:q,handler_base=Handler,subtype="ORDER_BOOK",
                         selector=lambda *a:([CODE,OTHER],{"status":"DISCOVERED"}),session_reader=lambda at:"REGULAR",seconds=0,disk_free=lambda p:2*MIN_FREE_BYTES)
            raw=next(Path(root).glob("ameiva_raw/*.jsonl"));rows=[json.loads(line) for line in raw.read_text().splitlines()]
            manifest=json.loads(raw.with_suffix(".jsonl.manifest.json").read_text())
            self.assertEqual([r["observation_kind"] for r in rows],["PUSH_CALLBACK","INITIAL_POLL"])
            self.assertEqual(manifest["callbacks"][CODE],1);self.assertEqual(manifest["initial_polls"][CODE],1)
        self.assertTrue(q.closed);self.assertFalse(q.assert_kwargs["is_first_push"])
        self.assertEqual(result["status"],"PARTIAL_CAPTURE_RESEARCH_ONLY")
        s=view.snapshot(datetime.now(timezone.utc),True)
        self.assertEqual((s["accepted"],s["rejected"]),(1,1))
        self.assertFalse(s["rows"][0]["recent_receipt"])
        self.assertIsNone(s["rows"][0]["exchange_quote_at"])
    def test_low_disk_no_connection(self):
        with tempfile.TemporaryDirectory() as root,patch.dict(os.environ,{"AMEIVA_MOOMOO_EXISTING_RIGHTS":"1"},clear=True):
            r=cycle(root,ResearchBooks(),threading.Event(),context_factory=lambda:self.fail("connection attempted"),session_reader=lambda at:"REGULAR",disk_free=lambda p:1)
        self.assertEqual(r["status"],"LOW_DISK_CAPTURE_PAUSED")
    def test_snapshot_coverage_no_stale_values(self):
        at=datetime(2026,12,18,15,5,tzinfo=timezone.utc);et=ZoneInfo("America/New_York")
        rows=[{"code":"US.SPY","last_price":600,"suspension":False,"update_time":"2026-12-18 10:04:30"},
              {"code":"US.QQQ","last_price":400,"suspension":False,"update_time":"2026-12-18 09:00:00"}]
        r=snapshot_spots(rows,["SPY","QQQ"],at,lambda t:"REGULAR",et)
        self.assertEqual(set(r),{"SPY"});self.assertEqual(r["SPY"]["source"],"MOOMOO_REPORTED_SNAPSHOT")
    def test_ack_required_and_no_old_push_promoted(self):
        b=ResearchBooks();at=datetime.now(timezone.utc);row=dict(code=CODE,received_at=(at-timedelta(seconds=1)).isoformat(),bid=1,ask=1.1,flags=[])
        b.start([CODE],require_ack=True);b.observe(row)
        self.assertFalse(b.snapshot(at,True)["rows"][0]["recent_receipt"])
        b.set_subscription(CODE,True)
        self.assertTrue(b.snapshot(at,True)["rows"][0]["recent_receipt"])
        b.finish();b.start([CODE],require_ack=True);b.set_subscription(CODE,True)
        self.assertFalse(b.snapshot(at,True)["rows"][0]["recent_receipt"])
        b.observe(dict(row,received_at=at.isoformat(),observation_kind="INITIAL_POLL"))
        self.assertFalse(b.snapshot(at,True)["rows"][0]["recent_receipt"])

class Readiness(unittest.TestCase):
    def test_distinguish_configuration_and_inference(self):
        at=datetime.now(timezone.utc)
        jobs={"local_model":{"state":"WAITING","last_success":at.isoformat(),"result":{"status":"INFERENCE_VALIDATED","inference_verified":True}}}
        s=summarize(jobs,{"rows":[]},at,"REGULAR",True,True,"R27")
        self.assertTrue(s["local_ai"]["inference_verified"]);self.assertTrue(s["moomoo"]["configured"])
        self.assertFalse(s["moomoo"]["exchange_quote_verified"]);self.assertFalse(s["execution_authorized"])
        self.assertFalse(summarize(jobs,{"rows":[]},at+timedelta(minutes=5),"REGULAR",True,True,"R27")["local_ai"]["inference_verified"])

class AI(unittest.TestCase):
    def tearDown(self):ollama._LAST.clear()
    def test_options_force_book_and_bridge_evidence(self):
        payloads=[]
        def transport(path,body,timeout):
            if path=="/api/tags":return {"models":[{"name":DEFAULT_MODEL}]}
            payloads.append(body)
            if "topics" in body["format"]["properties"]:r={"topics":["market","historical"]}
            else:r={"thesis":"Research only","bull_case":"Conditional","bear_case":"Conditional","invalidation":"Missing input","missing_evidence":"No exchange timestamp","evidence_refs":["moomoo_research","quote_bridge"]}
            return {"done":True,"message":{"content":json.dumps(r)}}
        with patch.dict(os.environ,{"AMEIVA_ENABLE_LOCAL_LLM":"1"},clear=True):
            r=ask("SPY options?",{"moomoo_research":{"rows":[{"underlying":"SPY","code":"actual-book"}]},"quote_bridge":{"status":"NO_RECENT_TIMESTAMPED_OPRA"}},
                {"answer":"Quantitative context","symbols":["SPY"],"decision":"PASS","execution_authorized":False},lambda *a:{"status":"REPORTED"},transport)
        self.assertEqual(r["llm_status"],"LOCAL_INFERENCE_COMPLETED");self.assertEqual(r["decision"],"PASS")
        self.assertIn("actual-book",payloads[-1]["messages"][-1]["content"])
        self.assertIn("NO_RECENT_TIMESTAMPED_OPRA",payloads[-1]["messages"][-1]["content"])
if __name__=="__main__":unittest.main()
