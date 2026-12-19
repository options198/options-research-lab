import json, os, subprocess, sys, tempfile, time, unittest, socket
from pathlib import Path
from datetime import datetime, timezone, timedelta
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import urlopen
from ameiva_build import DESK_REVISION
import astronaut_boot as boot
import ameiva_ollama_r26 as llm

AT=datetime(2026,12,19,3,tzinfo=timezone.utc)
class Recovery(unittest.TestCase):
    def test_lightweight_owned_child_identity(self):
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)/"astronaut_autonomous_status.json"
            state=dict(state="RUNNING",port=8766,execution_authorized=False,revision=DESK_REVISION,
                       child_pid=123,reported_at=AT.isoformat())
            p.write_text(json.dumps(state))
            pulse=dict(service="ameiva-terminal",desk_revision=DESK_REVISION,process_id=123,research_only=True,execution_authorized=False)
            seen=[]
            def fetch(url):
                seen.append(url)
                return pulse
            self.assertEqual(boot.ready(root,fetch,lambda:AT),"http://127.0.0.1:8766")
            self.assertEqual(seen,["http://127.0.0.1:8766/api/pulse"])
            self.assertIsNone(boot.ready(root,lambda u:dict(pulse,process_id=124),lambda:AT))
            self.assertIsNone(boot.ready(root,fetch,lambda:AT+timedelta(minutes=2)))
            p.write_text(json.dumps(dict(state,revision="older")))
            self.assertIsNone(boot.ready(root,fetch,lambda:AT))
    @patch.dict(os.environ,{"AMEIVA_OLLAMA_MODEL":"qwen3:4b-instruct"})
    def test_json_compat_retry(self):
        seen=[]
        def transport(path,body,timeout):
            seen.append(body)
            if len(seen)==1:raise HTTPError("http://localhost",400,"old format",{},None)
            return {"done":True,"message":{"content":'{"symbol":"SPY"}'}}
        schema={"type":"object","properties":{"symbol":{"type":"string"}},"required":["symbol"]}
        self.assertEqual(llm.chat("Test",{},schema,transport,json_compat=True,num_ctx=4096,timeout=420),{"symbol":"SPY"})
        self.assertEqual(len(seen),2);self.assertEqual(seen[1]["format"],"json")
        self.assertEqual(seen[0]["options"]["num_ctx"],4096)
    def test_resume_preserves_owned_worker_and_scheduling(self):
        with tempfile.TemporaryDirectory() as root,patch.object(boot,"DATA",Path(root)),patch.object(boot,"ready",return_value=None),patch.object(boot.sp,"Popen") as launch:
            boot.resume_existing()
            args,kwargs=launch.call_args
            self.assertEqual(args[0][-1],"worker")
            self.assertNotIn("powershell",str(args).lower())
            launch.reset_mock()
            with patch.object(boot,"ready",return_value="http://127.0.0.1:8766"):boot.resume_existing()
            launch.assert_not_called()
    def test_listener_available_during_slow_registration(self):
        # Actual HTTP in full feature mode; provider jobs are replaced with an intentional registration delay.
        # No network data or model requests in CI. This reproduces the startup dependency boundary.
        with tempfile.TemporaryDirectory() as root,socket.socket() as s:
            s.bind(("127.0.0.1",0));port=s.getsockname()[1];s.close()
            script="""import sys,time
import noesis_workspace as n
import ameiva_supervisor as a
n.forecast_freeze_worker=lambda *args:None
def slow(*args,**kwargs):time.sleep(12)
a.Supervisor.start=slow
n.serve(sys.argv[1],int(sys.argv[2]),True)
"""
            env=dict(os.environ,AMEIVA_ENABLE_LOCAL_LLM="1",AMEIVA_MOOMOO_EXISTING_RIGHTS="1")
            with (Path(root)/"test.log").open("wb") as out:
                proc=subprocess.Popen([sys.executable,"-u","-c",script,root,str(port)],stdout=out,stderr=subprocess.STDOUT,env=env)
                try:
                    end=time.monotonic()+20;pulse=None
                    while time.monotonic()<end and proc.poll() is None:
                        try:
                            with urlopen(f"http://127.0.0.1:{port}/api/pulse",timeout=1) as f:pulse=json.load(f)
                            break
                        except OSError:time.sleep(.15)
                    self.assertIsNotNone(pulse,(Path(root)/"test.log").read_text(errors="replace"))
                    self.assertEqual(pulse["desk_revision"],DESK_REVISION)
                    self.assertEqual(pulse["worker_initialization"]["phase"],"INITIALIZING_WORKERS")
                    self.assertFalse(pulse["execution_authorized"])
                finally:
                    proc.terminate();proc.wait(timeout=15)

if __name__=="__main__":unittest.main()
