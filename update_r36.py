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
    old=git("rev-parse","HEAD")
    if git("status","--porcelain","--untracked-files=no"):raise SystemExit("Local tracked edits exist. Repair stopped without changing anything.")
    if sp.run(["git","merge-base","--is-ancestor",old,target],cwd=ROOT).returncode:
        raise SystemExit("Existing revision is not an ancestor of this verified patch. No files or services changed.")
    os.environ["ASTRO_ROOT"]=str(ROOT)
    sys.path.insert(0,str(ROOT))
    from setup_ameiva import profile
    key=profile(ROOT,{"AMEIVA_MOOMOO_EXISTING_RIGHTS":"1"})[1]
    venv=Path(os.environ["LOCALAPPDATA"])/"Ameiva"/"environments"/("py313-"+key)
    py=venv/"Scripts"/"python.exe"
    marker=venv/"requirements-ready"
    if not (py.is_file() and marker.is_file() and marker.read_text().strip()==key):
        raise SystemExit("Required existing environment not found. No reinstall was attempted.")
    sp.run([str(py),"-B","-c","import numpy,pandas,scipy,exchange_calendars,yfinance,moomoo"],check=True)
    DATA.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as t:
        # A local staging archive tests the exact Git object; no ZIP is downloaded.
        stage=Path(t)/"stage";archive=Path(t)/"stage.zip"
        sp.run(["git","archive","--format=zip","-o",str(archive),target],cwd=ROOT,check=True)
        with zipfile.ZipFile(archive) as z:z.extractall(stage)
        r=sp.run([str(py),"-B","-m","unittest","discover","-s","tests","-p","test_astronaut*.py","-v"],cwd=stage,stdout=sp.PIPE,stderr=sp.STDOUT,timeout=100)
        (DATA/"update-tests.log").write_bytes(r.stdout);print(r.stdout.decode(errors="replace"),flush=True)
        if r.returncode:raise SystemExit("Repair test failed; existing running app was left unchanged.")
        r=sp.run([str(py),"-B","-m","unittest","-v","test_feeds_r32","test_r31_repair","test_brief_r33","test_r34"],cwd=stage,stdout=sp.PIPE,stderr=sp.STDOUT,timeout=100)
        print(r.stdout.decode(errors="replace"),flush=True)
        if r.returncode:raise SystemExit("Prior feed compatibility test failed; no checkout changes.")
    tags=try_ollama()
    print("Existing local models:",[m.get("name") for m in tags.get("models",[])],flush=True)
    # Stop only our own watchdog via the existing marker, never taskkill all Python.
    active()
    STOP.touch()
    try:
        for _ in range(90):
            if not active():break
            time.sleep(2)
        else:raise SystemExit("Existing Astronaut did not stop gracefully; no checkout changed.")
        git("checkout","--detach",target)
        try:
            sp.run([str(py),"-B","-c","import astronaut_ticker_ai,astronaut_free_feed,astronaut_research_cache,astronaut_indicative,noesis_workspace"],cwd=ROOT,check=True)
        except Exception:
            git("checkout","--detach",old)
            raise
    finally:STOP.unlink(missing_ok=True)
    print("Updated existing checkout; restarting the existing scheduled launcher.",flush=True)
    launcher=sp.run([sys.executable,"-u","astronaut_boot.py"],cwd=ROOT,timeout=300)
    if launcher.returncode:raise SystemExit("Launcher did not confirm readiness. Inspect AstronautData/setup.log.")
    for _ in range(60):
        try:
            status=json.loads((Path.home()/"astronaut_autonomous_status.json").read_text())
            port=status["port"]
            if port not in range(8766,8791):raise ValueError("unexpected port")
            base="http://127.0.0.1:"+str(port)
            pulse=local_json(base+"/api/pulse")
            if pulse.get("desk_revision")!="R36-TICKER-EVIDENCE":raise ValueError("old backend")
            live=local_json(base+"/api/feed-check",15)
            cache=live.get("free_research",{})
            coverage=live.get("ticker_ai_coverage",{})
            feed=live.get("free_broker_data",{})
            print("Research: "+str(cache.get("covered",0))+"/"+str(cache.get("expected",47))+" | Qwen receipts: "+str(coverage.get("ever_reviewed",0))+"/"+str(coverage.get("expected",47))+" | fresh dual: "+str(coverage.get("fresh_dual_reviewed",0))+" | broker snapshot: "+str(feed.get("status","WAITING")),flush=True)
            if coverage.get("expected",0)>0 and coverage.get("ever_reviewed")==coverage.get("expected") and cache.get("current_completed_count")==cache.get("expected"):
                print("Full configured watchlist has current historical data and recorded Qwen inference. Fresh intraday coverage is reported separately; research only.")
                break
            if cache.get("current_completed_count",0)>0 and not tags.get("models"):
                print("Observed data confirmed. No installed local model was observed; no model download was attempted.")
                break
        except (OSError,ValueError,KeyError,TypeError):pass
        time.sleep(5)
    else:print("Startup/data/model acceptance remains partial. Check the local feed-check endpoint and worker log.")
    print("No new package installation, paid subscription, or model download was performed.",flush=True)
    print("Data readiness: "+base+"/api/feed-check" if 'base' in locals() else "No confirmed local service URL.")
if __name__=="__main__":main(sys.argv[1])
