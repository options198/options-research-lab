"""Local HTTP integration checks; no vendor calls or credentials."""
import json,socket,subprocess,sys,tempfile,time,unittest
from pathlib import Path
from urllib.request import Request,build_opener,ProxyHandler
from urllib.error import HTTPError,URLError

class AmeivaHTTPTests(unittest.TestCase):
    def test_local_assistant_round_trip(self):
        with tempfile.TemporaryDirectory() as root:
            with socket.socket() as s:
                s.bind(("127.0.0.1",0));port=s.getsockname()[1]
            base="http://127.0.0.1:"+str(port)
            script=Path(__file__).resolve().parents[1]/"noesis_workspace.py"
            opener=build_opener(ProxyHandler({}))
            child=subprocess.Popen([sys.executable,str(script),"--root",root,"--port",str(port)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            try:
                for _ in range(60):
                    if child.poll() is not None:self.fail("workspace terminated before health check")
                    try:
                        with opener.open(base+"/healthz",timeout=.5) as f:health=json.load(f)
                        break
                    except (OSError,URLError):time.sleep(.1)
                else:self.fail("workspace health timeout")
                self.assertEqual(health["release"],"0.5.1-founder-rc1")
                with opener.open(base+"/api/pulse",timeout=2) as f:pulse=json.load(f)
                self.assertEqual(pulse["process_id"],child.pid)
                self.assertTrue(pulse["research_only"])
                self.assertFalse(pulse["execution_authorized"])
                with opener.open(base+"/api/data-readiness",timeout=5) as f:data_readiness=json.load(f)
                self.assertEqual(len(data_readiness["components"]),11)
                self.assertFalse(data_readiness["execution_authorized"])
                self.assertEqual(data_readiness["decision"],"PASS")
                with opener.open(base+"/",timeout=2) as f:desk=f.read().decode()
                self.assertIn("Intelligence Desk",desk)
                self.assertIn("/api/desk",desk)
                self.assertIn("/api/ask",desk)
                with opener.open(base+"/desk",timeout=2) as f:self.assertEqual(f.read().decode(),desk)
                with opener.open(base+"/api/desk",timeout=5) as f:desk_state=json.load(f)
                self.assertEqual(desk_state["schema"],"AMEIVA_DESK_R12")
                self.assertEqual(desk_state["alerts"],[])
                self.assertFalse(desk_state["execution_authorized"])
                self.assertFalse(desk_state["shadow_validation"]["adaptive_selection_authorized"])
                with opener.open(base+"/api/alert-events",timeout=5) as f:
                    self.assertIn("text/event-stream",f.headers["Content-Type"])
                    self.assertEqual(f.readline().decode().strip(),"event: receipts")
                    payload=json.loads(f.readline().decode().removeprefix("data: "))
                    self.assertFalse(payload["execution_authorized"])
                    self.assertEqual(payload["rows"],[])
                with opener.open(base+"/classic",timeout=2) as f:page=f.read().decode()
                self.assertIn("Research",page)
                self.assertIn("Markets",page)
                self.assertIn("Run research",page)
                self.assertIn("DEFAULT_SCAN",page)
                self.assertIn("Yahoo OHLCV",page)
                self.assertIn("Quote integrity diagnostics",page)
                self.assertIn("Charts with observations",page)
                self.assertIn("Read complete research narrative",page)
                self.assertIn("PYTHON ENGINE",page)
                self.assertEqual(health["python_backend"],"connected")
                self.assertTrue(health["modules_ready"])
                self.assertIn("/api/ask",page)
                with opener.open(base+"/api/state",timeout=5) as f:state=json.load(f)
                self.assertTrue(state["python_backend"]["connected"])
                self.assertEqual(desk_state["market_snapshot_id"],state["market"]["snapshot_id"])
                self.assertEqual(state["opportunities"]["status"],"NO_CANONICAL_CANDIDATES")
                self.assertEqual(state["evidence_bundle_status"]["status"],"MISSING")
                self.assertEqual(state["operational_status"]["charts"]["signal_eligible"],0)
                self.assertFalse(state["operational_status"]["execution_authorized"])
                payload=json.dumps({"question":"Analyze NVDA chart","external_model":False}).encode()
                def post(origin):
                    return opener.open(Request(base+"/api/ask",data=payload,headers={"Origin":origin,"Content-Type":"application/json"}),timeout=5)
                with post(base) as f:answer=json.load(f)
                self.assertEqual(answer["symbols"],["NVDA"])
                self.assertEqual(answer["decision"],"PASS")
                self.assertEqual(answer["mode"],"LOCAL_RESEARCH_ROUTER")
                self.assertTrue(answer["python_backend"]["connected"])
                with self.assertRaises(HTTPError) as cm:post("https://untrusted.example")
                self.assertEqual(cm.exception.code,403)
            finally:
                child.terminate()
                try:child.wait(timeout=5)
                except subprocess.TimeoutExpired:child.kill();child.wait()
if __name__=="__main__":unittest.main()
