import json,os,tempfile,unittest
from datetime import datetime,timezone,timedelta
from unittest.mock import patch
from ameiva_agent import ask,recall,forget,model_agent,shortlist,dispatch
from ameiva_flow import analyze
from ameiva_stream_status import read

class AgentTests(unittest.TestCase):
    def setUp(self):
        self.state={"asof":"2026-12-16T16:00:00+00:00","market":{"rows":[],"status":"MISSING"},"contracts":{"rows":[],"status":"MISSING"},"historical_context":{"symbols":{}},"tape":{},"research":{}}
    def test_memory_isolated_and_deletable(self):
        with tempfile.TemporaryDirectory() as root:
            a=ask("Analyze NVDA",self.state,root,remember_turn=True)
            b=ask("What about its options?",self.state,root,session=a["session"],remember_turn=True)
            self.assertEqual(b["symbols"],["NVDA"])
            self.assertEqual(len(recall(root,a["session"])),2)
            self.assertEqual(recall(root,"a"*32),[])
            forget(root,a["session"]);self.assertEqual(recall(root,a["session"]),[])
    def test_no_paid_call_default(self):
        with tempfile.TemporaryDirectory() as root,patch("ameiva_agent.api") as api:
            a=ask("NVDA contracts",self.state,root)
            api.assert_not_called();self.assertEqual(a["candidate_dossiers"]["status"],"NO_MATCHING_DOSSIER")
    def test_function_loop(self):
        calls=[]
        def transport(payload,key):
            calls.append(payload)
            if len(calls)==1:return {"output":[{"type":"function_call","name":"contract_dossiers","arguments":json.dumps({"symbols":["NVDA"]}),"call_id":"call_1"}]}
            self.assertEqual(payload["input"][-1]["call_id"],"call_1")
            self.assertEqual(json.loads(payload["input"][-1]["output"])["decision"],"PASS")
            return {"output":[{"type":"message","content":[{"type":"output_text","text":"No canonical dossier available."}]}]}
        with tempfile.TemporaryDirectory() as root,patch.dict(os.environ,{"AMEIVA_ENABLE_LLM":"1","OPENAI_API_KEY":"synthetic-test-key","AMEIVA_OPENAI_MODEL":"mock","AMEIVA_ENABLE_WEB":"0"}):
            local=ask("NVDA options",self.state,root)
            r=model_agent("NVDA options",self.state,local,[],transport)
            self.assertEqual(r["mode"],"MODEL_RESEARCH_AGENT");self.assertEqual(r["decision"],"PASS")
            self.assertEqual(len(calls),2);self.assertNotIn({"type":"web_search"},calls[0]["tools"])
    def test_hosted_narration_without_local_tool_is_not_promoted(self):
        def transport(payload,key):
            self.assertEqual(payload["tool_choice"],"required")
            return {"output":[{"type":"message","content":[{"type":"output_text","text":"Unsupported thesis"}]}]}
        with tempfile.TemporaryDirectory() as root,patch.dict(os.environ,{"AMEIVA_ENABLE_LLM":"1","OPENAI_API_KEY":"synthetic-test-key","AMEIVA_OPENAI_MODEL":"mock","AMEIVA_ENABLE_WEB":"0"}):
            local=ask("NVDA options",self.state,root)
            r=model_agent("NVDA options",self.state,local,[],transport)
            self.assertEqual(r["mode"],"LOCAL_RESEARCH_ROUTER")
            self.assertEqual(r["answer"],local["answer"])
            self.assertIn("agent unavailable",r["llm_status"])

    def test_shortlist_refuses_future_or_missing_asof(self):
        p={"symbol":"NVDA","decision_at":"2026-12-16T16:00:01+00:00","data_kind":"PROSPECTIVE_RESEARCH"}
        self.state["research"]["decision_packet"]={"result":p}
        r=shortlist(self.state,["NVDA"])
        self.assertEqual(r["status"],"FUTURE_PACKET_REJECTED")
        self.assertEqual(r["candidates"],[])
        self.state.pop("asof")
        self.assertEqual(shortlist(self.state,["NVDA"])["status"],"INVALID_PACKET_CHRONOLOGY")
    def test_unknown_tool(self):
        with self.assertRaises(ValueError):dispatch("place_order",{"symbols":["NVDA"]},self.state)
    def test_missing_stream(self):
        with tempfile.TemporaryDirectory() as root,patch.dict(os.environ,{"NOESIS_LEDGER":root+"/missing.sqlite3"}):
            self.assertEqual(read(root,self.state["asof"])["status"],"MISSING_STREAM")
    def test_flow_intent(self):
        with tempfile.TemporaryDirectory() as root:
            a=ask("Institutional flow for NVDA",self.state,root)
            self.assertIn("flow",a["tools"]);self.assertIn("MISSING_FLOW",a["answer"])
class FlowTests(unittest.TestCase):
    def fixture(self):
        at=datetime(2026,12,16,16,tzinfo=timezone.utc)
        t={"id":"1","condition":"REGULAR_SINGLE_LEG","multiplier":100,"trade_at":(at-timedelta(seconds=2)).isoformat(),"quote_at":(at-timedelta(seconds=3)).isoformat(),"captured_at":(at-timedelta(seconds=1)).isoformat(),"delta_at":(at-timedelta(seconds=3)).isoformat(),"spot_at":(at-timedelta(seconds=3)).isoformat(),"bid":2,"ask":3,"price":3,"quantity":10,"spot":120,"delta":0.5,"side":"C","symbol":"NVDA"}
        return at,{"schema":"AMEIVA_FLOW_R1","source":"synthetic test only","received_at":at.isoformat(),"window_start":(at-timedelta(minutes=1)).isoformat(),"trades":[t,dict(t,id="2",price=2.5),dict(t,id="3",condition="COMPLEX"),t]}
    def test_signed_delta_and_unknown(self):
        at,e=self.fixture();r=analyze(e,at.isoformat());x=r["rows"][0]
        self.assertEqual(x["estimated_signed_delta_notional"],0)
        self.assertEqual(x["classified"],0);self.assertEqual(x["observed"],1)
        self.assertEqual(x["premium_dollars"],2500)
        self.assertEqual(x["unknown"],1);self.assertEqual(r["duplicates"],2);self.assertEqual(r["invalid"],1);self.assertFalse(r["institutional_identity_verified"])
    def test_stale_capture_rejected(self):
        at,e=self.fixture()
        with self.assertRaises(ValueError):analyze(e,(at+timedelta(seconds=61)).isoformat())
if __name__=="__main__":unittest.main()
