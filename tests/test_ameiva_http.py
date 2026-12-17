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
                self.assertEqual(health["build_id"],"strategy-lab-r4")
                with opener.open(base+"/",timeout=2) as f:page=f.read().decode()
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
                self.assertEqual(state["build_id"],"strategy-lab-r4")
                self.assertEqual(state["opportunities"]["status"],"NO_CANONICAL_CANDIDATES")
                self.assertEqual(state["evidence_bundle_status"]["status"],"MISSING")
                self.assertEqual(state["operational_status"]["charts"]["signal_eligible"],0)
                self.assertFalse(state["operational_status"]["execution_authorized"])
                self.assertIn("Strategy Lab", page)
                inputs = dict(side="C", spot=100, strike=100, target=103, quantity=2,
                              paid=2, iv=40, drop=10, hours=48, spread=.06, rate=4)
                req = Request(base+"/api/lab", data=json.dumps(inputs).encode(),
                              headers={"Origin":base,"Content-Type":"application/json"})
                with opener.open(req,timeout=5) as f:
                    scenario=json.load(f)
                self.assertFalse(scenario["live_authorized"])
                self.assertEqual(scenario["kind"],"MANUAL_SCENARIO_ONLY")
                self.assertEqual(scenario["rows"][-1]["stress"]["target_net"],198.70)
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
