"""Headless bounded restart supervisor for the private localhost research desk."""
import argparse
from contextlib import contextmanager
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from urllib.request import build_opener,ProxyHandler
from start_ameiva import WORKSPACE_PORTS,available,health,select_port
from ameiva_build import DESK_REVISION

def utc():return datetime.now(timezone.utc).isoformat()

@contextmanager
def singleton(path):
    """OS-held lock; stale files are safe, other processes are not terminated."""
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("a+b") as f:
        f.seek(0,os.SEEK_END)
        if f.tell()==0:f.write(b"0");f.flush()
        f.seek(0)
        if os.name=="nt":
            import msvcrt
            msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            try:yield
            finally:f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
        else:
            import fcntl
            fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
            try:yield
            finally:fcntl.flock(f,fcntl.LOCK_UN)

def status_write(root,**state):
    root=Path(root);root.mkdir(parents=True,exist_ok=True)
    path=root/"astronaut_autonomous_status.json";tmp=root/("astronaut_autonomous_status."+str(os.getpid())+".tmp")
    value=dict(schema="ASTRONAUT_AUTONOMOUS_V1",reported_at=utc(),watchdog_pid=os.getpid(),
               revision=DESK_REVISION,research_only=True,execution_authorized=False,**state)
    try:
        tmp.write_text(json.dumps(value,indent=2,allow_nan=False),encoding="utf-8")
        for retry in range(8):
            try:
                os.replace(tmp,path)
                break
            except PermissionError:
                if retry==7:raise
                time.sleep(.05*(retry+1))
    finally:tmp.unlink(missing_ok=True)

def backend_command(script):
    # Start the actual interpreter directly on Windows. Keep the exact import
    # paths of the verified venv, without a second launcher PID.
    base=getattr(sys,'_base_executable',None)
    if sys.platform!='win32' or not base or sys.prefix==sys.base_prefix:
        return [sys.executable,'-u',str(script)]
    import base64
    config=base64.b64encode(json.dumps([sys.executable,sys.prefix,sys.exec_prefix,sys.path]).encode()).decode()
    code=("import sys,json,base64,runpy;"
          "sys.executable,sys.prefix,sys.exec_prefix,sys.path=json.loads(base64.b64decode(sys.argv.pop(1)));"
          "sys.argv.pop(0);runpy.run_path(sys.argv[0],run_name='__main__')")
    return [base,'-I','-u','-c',code,config,str(script)]

def probe(port):
    try:
        with build_opener(ProxyHandler({})).open(f"http://127.0.0.1:{port}/api/pulse",timeout=3) as f:
            data=json.loads(f.read(65536))
            return data if isinstance(data,dict) else {}
    except (OSError,ValueError):return {}

def matches(value,pid):
    return (value.get("service")=="ameiva-terminal" and value.get("desk_revision")==DESK_REVISION
            and value.get("process_id")==pid and value.get("research_only") is True
            and value.get("execution_authorized") is False)

def stop_child(child):
    if child.poll() is None:
        child.terminate()
        try:child.wait(timeout=10)
        except subprocess.TimeoutExpired:child.kill();child.wait(timeout=10)

def restart_delay(failures):
    return min(300,5*2**min(max(failures-1,0),6))

def supervise(code_root,data_root,*,poll_seconds=10,startup_seconds=180,max_failures=3,clock=time.monotonic,sleep=time.sleep,popen=subprocess.Popen,probe_fn=probe,select=select_port,occupied=None,status=status_write,max_cycles=None):
    """Restart only our own child; never adopt/kill old or unrelated services."""
    def publish(*args,**fields):
        # A locked status file must never bring down a healthy HTTP process.
        try:
            status(*args,**fields)
        except OSError as exc:
            print(utc(),"status write failed",type(exc).__name__,flush=True)
    root=Path(data_root);code_root=Path(code_root);attempts=0;cycles=0
    occupied=occupied or (lambda:any(not available(p) and (probe(p).get("service")=="ameiva-terminal" or health(p).get("service")=="ameiva-terminal") for p in WORKSPACE_PORTS))
    while max_cycles is None or cycles<max_cycles:
        if (root/"astronaut_autonomous.stop").exists():
            publish(root,state="STOPPED_BY_REQUEST");return 0
        cycles+=1
        if occupied():
            publish(root,state="BLOCKED_EXISTING_TERMINAL",detail="Close the other launcher normally before starting autonomy.")
            return 2
        port=select()
        if port is None:
            publish(root,state="BLOCKED_NO_PORT")
            return 2
        child=None;started=clock();was_healthy=False;misses=0;healthy_since=None
        try:
            publish(root,state="STARTING",port=port,restart_attempts=attempts)
            log=root/"astronaut_terminal.log"
            # Rotate only this supervisor's own log, never market journals.
            if log.exists() and log.stat().st_size>10_000_000:
                os.replace(log,root/"astronaut_terminal.previous.log")
            with log.open("a",encoding="utf-8") as output:
                child=popen(backend_command(code_root/"noesis_workspace.py")+["--root",str(root),"--port",str(port),"--collect-context"],cwd=code_root,stdout=output,stderr=subprocess.STDOUT)
                while child.poll() is None:
                    if (root/"astronaut_autonomous.stop").exists():
                        stop_child(child);publish(root,state="STOPPED_BY_REQUEST");return 0
                    p=probe_fn(port);healthy=matches(p,child.pid)
                    if not healthy:
                        print(utc(),"pulse mismatch expected",child.pid,"reported",p.get("process_id"),"revision",p.get("desk_revision"),file=output,flush=True)
                    if healthy:
                        was_healthy=True;misses=0
                        if healthy_since is None:healthy_since=clock()
                        if clock()-healthy_since>=300:attempts=0
                        publish(root,state="RUNNING",port=port,child_pid=child.pid,restart_attempts=attempts,
                               data_status="SEE_LOCAL_API_DATA_READINESS")
                    elif was_healthy:
                        healthy_since=None
                        misses+=1
                        publish(root,state="DEGRADED_HEARTBEAT",port=port,child_pid=child.pid,misses=misses)
                        if misses>=max_failures:break
                    elif clock()-started>=startup_seconds:
                        break
                    sleep(poll_seconds)
                rc=child.poll()
                reason="PROCESS_EXIT" if rc is not None else ("HEARTBEAT_TIMEOUT" if was_healthy else "STARTUP_TIMEOUT")
                print(utc(),"backend exit or heartbeat timeout",child.pid,rc,reason,"misses",misses,flush=True,file=output)
        except KeyboardInterrupt:
            if child is not None:stop_child(child)
            publish(root,state="STOPPED")
            return 0
        except OSError as exc:
            print(utc(),"supervisor error",repr(exc),flush=True)
            publish(root,state="RESTART_REQUIRED",error=type(exc).__name__)
        finally:
            if child is not None:stop_child(child)
        attempts+=1
        delay=restart_delay(attempts)
        publish(root,state="RESTART_BACKOFF",restart_attempts=attempts,retry_seconds=delay)
        if max_cycles is None or cycles<max_cycles:
            # Poll stop marker throughout backoff; no long uninterruptible sleep.
            remaining=delay
            while remaining>0 and not (root/"astronaut_autonomous.stop").exists():
                step=min(5,remaining);sleep(step);remaining-=step
    return 1

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--root",default=os.environ.get("USERPROFILE",str(Path.home())))
    args=parser.parse_args()
    root=Path(args.root)
    try:
        with singleton(root/"astronaut_autonomous.lock"):
            return supervise(Path(__file__).resolve().parent,root,max_failures=9)
    except OSError as exc:
        print("Autonomy unavailable: "+type(exc).__name__,flush=True)
        return 2
if __name__=="__main__":raise SystemExit(main())

