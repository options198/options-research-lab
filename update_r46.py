"""Pinned in-place Windows repair. Existing Python and model only; no pip, ZIP download, or order calls."""
import json,os,subprocess as sp,sys,time,tempfile,zipfile,shutil,re
from pathlib import Path
from urllib.request import build_opener,ProxyHandler
from urllib.error import URLError
ROOT=Path.cwd().resolve()
DATA=Path.home()/"AstronautData"
STOP=Path.home()/"astronaut_autonomous.stop"
def git(*args):return sp.check_output(["git",*args],cwd=ROOT,text=True).strip()
def active():
    cmd=r'''$ErrorActionPreference='Stop'; @(Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -and $_.CommandLine.Contains($env:ASTRO_ROOT) -and $_.CommandLine -match 'astronaut_boot.py.*(worker|tape)|astronaut_autonomous.py|setup_ameiva.py|noesis_workspace.py' }).Count'''
    return int(sp.check_output(["powershell.exe","-NoProfile","-Command",cmd],text=True))
def local_json(url,timeout=5):
    with build_opener(ProxyHandler({})).open(url,timeout=timeout) as f:return json.load(f)
def try_ollama():
    try:return local_json("http://127.0.0.1:11434/api/tags",3)
    except (OSError,ValueError):pass
    exe=shutil.which("ollama.exe") or shutil.which("ollama")
    if not exe:
        candidate=Path(os.environ["LOCALAPPDATA"])/"Programs"/"Ollama"/"ollama.exe"
        if candidate.is_file():exe=str(candidate)
    if not exe:
        print("Existing Ollama not found. Python stock research will still load; no model downloaded.")
        return {}
    env=dict(os.environ,OLLAMA_HOST="127.0.0.1:11434",OLLAMA_NO_CLOUD="1")
    with (DATA/"ollama-repair.log").open("ab") as output:
        sp.Popen([exe,"serve"],env=env,stdout=output,stderr=sp.STDOUT,
                 creationflags=getattr(sp,"CREATE_NO_WINDOW",0))
    for _ in range(12):
        try:return local_json("http://127.0.0.1:11434/api/tags",2)
        except (OSError,ValueError):time.sleep(1)
    return {}
def main(target):
    if sys.platform!="win32" or not re.fullmatch(r"[0-9a-f]{40}",target):raise SystemExit("Windows and exact commit required.")
    if git("rev-parse","--show-toplevel").replace("\\","/").lower()!=str(ROOT).replace("\\","/").lower():raise SystemExit("Run only in your existing repository root.")
    if STOP.exists():raise SystemExit("Existing stop request preserved.")
    old=git("rev-parse","HEAD")
    if git("status","--porcelain","--untracked-files=no"):raise SystemExit("Local tracked edits exist. Repair stopped without changing anything.")
    if sp.run(["git","merge-base","--is-ancestor",old,target],cwd=ROOT).returncode:
        raise SystemExit("Existing revision is not an ancestor of this verified patch. No files or services changed.")
    os.environ["ASTRO_ROOT"]=str(ROOT)
    sys.path.insert(0,str(ROOT))
    current=False
    if old==target:
        import astronaut_boot as already
        live=already.ready()
        if live:
            print("Current verified backend already running: "+live,flush=True)
            current=True

    from setup_ameiva import profile
    key=profile(ROOT,{"AMEIVA_MOOMOO_EXISTING_RIGHTS":"1"})[1]
    venv=Path(os.environ["LOCALAPPDATA"])/"Ameiva"/"environments"/("py313-"+key)
    py=venv/"Scripts"/"python.exe"
    marker=venv/"requirements-ready"
    if not (py.is_file() and marker.is_file() and marker.read_text().strip()==key):
        raise SystemExit("Required existing environment not found. No reinstall was attempted.")
    sp.run([str(py),"-B","-c","import numpy,pandas,scipy,exchange_calendars,yfinance,moomoo"],check=True)
    if current:
        return verify_running(already,py)
    DATA.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as t:
        # A local staging archive tests the exact Git object; no ZIP is downloaded.
        stage=Path(t)/"stage";archive=Path(t)/"stage.zip"
        sp.run(["git","archive","--format=zip","-o",str(archive),target],cwd=ROOT,check=True)
        with zipfile.ZipFile(archive) as z:z.extractall(stage)
        r=sp.run([str(py),"-B","-m","unittest","discover","-s","tests","-p","test_astronaut_*.py","-v"],cwd=stage,stdout=sp.PIPE,stderr=sp.STDOUT,timeout=600)
        (DATA/"update-tests.log").write_bytes(r.stdout);print(r.stdout.decode(errors="replace"),flush=True)
        if r.returncode:raise SystemExit("Repair test failed; existing running app was left unchanged.")
    tags=try_ollama()
    print("Existing local models:",[m.get("name") for m in tags.get("models",[])],flush=True)
    # Stop only our own watchdog via the existing marker, never taskkill all Python.
    active()
    STOP.touch(exist_ok=False)
    try:
        for _ in range(90):
            if not active():break
            time.sleep(2)
        else:raise SystemExit("Existing Astronaut did not stop gracefully; no checkout changed.")
        git("checkout","--detach",target)
        try:
            sp.run([str(py),"-B","-c","import astronaut_learning_r46,astronaut_shadow_r45,astronaut_quant_r38,astronaut_ticker_ai,astronaut_free_feed,astronaut_research_cache,astronaut_indicative,noesis_workspace"],cwd=ROOT,check=True)
        except Exception:
            git("checkout","--detach",old)
            raise
    finally:STOP.unlink(missing_ok=True)
    print("Updated existing checkout; resuming the existing worker without reinstalling or registering a new task.",flush=True)
    # Launch only the existing recovery worker. The command returns immediately; do
    # not kill a launcher that is still waiting for a slow Qwen or vendor connection.
    import importlib
    for name in ("astronaut_boot","ameiva_build"):sys.modules.pop(name,None)
    import astronaut_boot as boot
    boot.resume_existing()
    deadline=time.monotonic()+150
    base=None
    while time.monotonic()<deadline:
        base=boot.ready()
        if base:break
        time.sleep(3)
    if not base:
        print("The existing worker was requested but its current revision heartbeat is not confirmed. No process was killed.")
        for path in (Path.home()/"astronaut_autonomous_status.json", DATA/"resume.log", DATA/"setup.log",Path.home()/"astronaut_terminal.log"):
            try:
                with path.open("rb") as f:
                    f.seek(0,2);f.seek(max(0,f.tell()-6000));tail=f.read().decode(errors="replace")
                print("\nDIAGNOSTIC: "+str(path)+"\n"+"\n".join(tail.splitlines()[-12:]),flush=True)
            except OSError:pass
        return 2
    print("Verified running backend: "+base,flush=True)
    return verify_running(boot,py)


def verify_running(boot,py):
    print("Checking the local research journal independently of HTTP...",flush=True)
    audit=sp.run([str(py),"-B","astronaut_recovery_r39.py","--replay","--journal-only"],cwd=ROOT)
    if audit.returncode:
        print("Journal verification failed. Existing worker preserved.",flush=True)
        return 3
    try:
        return observe(boot)
    except (OSError,ValueError,RuntimeError,KeyError,TypeError) as exc:
        print("Verification incomplete",type(exc).__name__,str(exc)[:140],flush=True)
        return 2


def stable(boot,clock=time.monotonic,sleep=time.sleep):
    """Sample one owned process for five minutes, restarting the window after a miss."""
    deadline=clock()+600
    start=owner=None
    while clock()<deadline:
        samples=[]
        def fetch(url):
            pulse=local_json(url,8)
            samples.append(pulse)
            return pulse
        base=boot.ready(fetch=fetch)
        if not base:
            start=None
            print("Heartbeat missed. Waiting for owned service. No restart requested.",flush=True)
            sleep(10)
            continue
        pulse=samples[-1]
        pid=pulse["process_id"]
        phase=pulse["worker_initialization"]["phase"]
        if phase=="WORKER_INITIALIZATION_FAILED":
            raise RuntimeError("Worker initialization failed")
        if start is None or pid!=owner:
            owner,start=pid,clock()
        print("PID",pid,phase,"OpenD",pulse.get("opend"),"local Qwen enabled",pulse.get("local_qwen_enabled"),
              "sampled seconds",int(clock()-start),flush=True)
        if clock()-start>=300 and phase=="WORKERS_REGISTERED" and pulse.get("local_qwen_enabled") is True:
            return base,pulse
        sleep(30)
    raise RuntimeError("No stable five-minute window. Check astronaut_terminal.log")


def observe(boot):
    from launch_astronaut import snapshot
    base,pulse=stable(boot)
    for attempt in range(3):
        try:
            feed=local_json(base+"/api/feed-check",90)
            summary=snapshot(feed)
            break
        except (OSError,ValueError):
            if attempt==2:raise
            time.sleep(10)
    last=[]
    def fetch(url):
        last.append(local_json(url,8))
        return last[-1]
    if boot.ready(fetch=fetch)!=base or last[-1]["process_id"]!=pulse["process_id"]:
        raise RuntimeError("Backend changed during coverage verification")
    pulse=last[-1]
    print("Verified terminal",base,flush=True)
    import webbrowser
    try:webbrowser.open(base)
    except Exception:pass
    print("47-symbol research snapshot",json.dumps(summary,default=str))
    missing=sorted(k for k,v in feed["ticker_ai_coverage"]["symbols"].items()
                   if v.get("current_model_integrated") is not True)
    print("Still awaiting current model evidence:",", ".join(missing) or "none")
    if pulse.get("opend",{}).get("status")!="QUOTE_LOGIN_OK":
        print("Check OpenD sign-in locally. Automatic retries continue. Options permissions separate.")
    if missing or summary["daily"]!=47 or summary["complete_daily"]!=47:
        print("Partial coverage. Workers remain active. PASS / no execution.")
    return 0
if __name__=="__main__":raise SystemExit(main(sys.argv[1]))
