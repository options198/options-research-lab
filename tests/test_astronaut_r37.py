import json, os, subprocess, sys, tempfile, time, unittest, socket
from pathlib import Path
from datetime import datetime, timezone, timedelta
from unittest.mock import patch
from urllib.error import HTTPError
from astronaut_autonomous import backend_command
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
        # Cold imports on Windows are separate from listener responsiveness.
        # Use a closed marker for synchronization. Never give the subprocess
        # an inheritable log file inside the directory we must remove.
        from http.client import HTTPConnection
        script = """import sys, threading
from pathlib import Path
sys.path.insert(0,sys.argv.pop(1))
import noesis_workspace as n
import ameiva_supervisor as a
n.forecast_freeze_worker=lambda *args:None
gate = threading.Event()
def slow(*args, **kwargs):
    (Path(sys.argv[1]) / "registering").touch()
    gate.wait(120)
a.Supervisor.start=slow
n.serve(sys.argv[1],int(sys.argv[2]),True)
"""
        env=dict(os.environ,AMEIVA_ENABLE_LOCAL_LLM="1",AMEIVA_MOOMOO_EXISTING_RIGHTS="1",
                 PYTHONIOENCODING="utf-8")
        with tempfile.TemporaryDirectory() as root:
            with socket.socket() as sock:
                sock.bind(("127.0.0.1",0))
                port=sock.getsockname()[1]
            marker=Path(root)/"registering"
            # Use the same direct interpreter launch as the watchdog. Windows
            # venv python.exe can be a redirector with its own PID.
            probe_script=Path(root)/"listener_probe.py"
            probe_script.write_text(script,encoding="utf-8")
            repo=Path(__file__).resolve().parents[1]
            command=backend_command(probe_script)+[str(repo),root,str(port)]
            with subprocess.Popen(command,cwd=repo,
                                  stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                                  stdin=subprocess.DEVNULL,env=env,close_fds=True) as proc:
                try:
                    deadline=time.monotonic()+120
                    while not marker.exists() and proc.poll() is None and time.monotonic()<deadline:
                        time.sleep(.1)
                    if not marker.exists():
                        self.fail(f"Worker registration did not start within 120s (exit={proc.poll()})")
                    # Direct loopback avoids Windows proxy discovery. Registration
                    # is still blocked when this real HTTP request is served.
                    conn=HTTPConnection("127.0.0.1",port,timeout=10)
                    try:
                        conn.request("GET","/api/pulse")
                        response=conn.getresponse()
                        self.assertEqual(response.status,200)
                        pulse=json.load(response)
                    finally:
                        conn.close()
                    self.assertEqual(pulse["process_id"],proc.pid)
                    self.assertEqual(pulse["desk_revision"],DESK_REVISION)
                    self.assertEqual(pulse["worker_initialization"]["phase"],"INITIALIZING_WORKERS")
                    self.assertTrue(pulse["research_only"])
                    self.assertFalse(pulse["execution_authorized"])
                finally:
                    if proc.poll() is None:
                        proc.terminate()
                    try:
                        output,_=proc.communicate(timeout=15)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        output,_=proc.communicate(timeout=10)
                    if sys.exc_info()[0] is not None:
                        print("Listener subprocess output:",output[-4000:].decode("utf-8","replace"))

if __name__=="__main__":unittest.main()
