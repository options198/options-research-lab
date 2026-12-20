"""One-click dependency bootstrap. Isolates dependencies by Python and requirement hash."""
import argparse,hashlib,os,struct,subprocess,sys,venv
from pathlib import Path

def profile(root,environ=None):
    env=os.environ if environ is None else environ
    paths=[Path(root)/"requirements.txt"]
    if env.get("AMEIVA_ENABLE_OPTION_STREAM")=="1":paths.append(Path(root)/"requirements-stream.txt")
    if env.get("AMEIVA_MOOMOO_EXISTING_RIGHTS")=="1":paths.append(Path(root)/"requirements-moomoo.txt")
    h=hashlib.sha256()
    for p in paths:h.update(p.name.encode()+b"\0"+p.read_bytes()+b"\0")
    return paths,h.hexdigest()[:20]

def choose_local_qwen(environ=None, transport=None):
    """Only choose among already installed local tags. Never pull any model."""
    env=os.environ if environ is None else environ
    if env.get("AMEIVA_OLLAMA_MODEL") and env["AMEIVA_OLLAMA_MODEL"]!="qwen3:4b-instruct":
        return env["AMEIVA_OLLAMA_MODEL"]
    import re
    if transport is None:
        import json
        from urllib.request import build_opener,ProxyHandler
        def transport():
            with build_opener(ProxyHandler({})).open("http://127.0.0.1:11434/api/tags",timeout=3) as response:
                return json.loads(response.read(500_000))
    try:
        names=[m.get("name") or m.get("model") for m in transport().get("models",[])]
        eligible=[s for s in names if isinstance(s,str) and re.fullmatch(r"qwen[a-zA-Z0-9_.-]*(?::[a-zA-Z0-9_.-]+)?",s,re.I) and "cloud" not in s.lower()]
        for preferred in ("qwen3:4b-instruct","qwen3:4b","qwen3:latest","qwen2.5:7b","qwen2.5:3b"):
            if preferred in eligible:return preferred
        if eligible:return sorted(eligible)[0]
    except Exception:pass
    return env.get("AMEIVA_OLLAMA_MODEL","qwen3:4b-instruct")

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--autonomous",action="store_true")
    parser.add_argument("--existing-moomoo-rights",action="store_true")
    parser.add_argument("--local-model",action="store_true")
    args=parser.parse_args()
    if args.autonomous:
        # Never enable paid feeds, hosted AI, or trade write permissions from unattended mode.
        os.environ.update(AMEIVA_ENABLE_OPTION_STREAM="0",AMEIVA_OPRA_COLLECTION_APPROVED="0",
                          AMEIVA_OPRA_PREFLIGHT_APPROVED="0",AMEIVA_ENABLE_LLM="0",AMEIVA_ENABLE_WEB="0",
                          AMEIVA_MOOMOO_EXISTING_RIGHTS="1" if args.existing_moomoo_rights else "0",
                          AMEIVA_MOOMOO_AUTO_DISCOVERY="1" if args.existing_moomoo_rights else "0",
                          AMEIVA_MOOMOO_SYMBOLS="SPY,QQQ",AMEIVA_MOOMOO_ROTATING_WATCH="1",
                          AMEIVA_MOOMOO_CODES="",AMEIVA_ENABLE_LOCAL_LLM="1" if args.local_model else "0")
        if args.local_model:os.environ["AMEIVA_OLLAMA_MODEL"]=choose_local_qwen()
        # SEC requires a real identifying contact provided locally, not fabricated by the app.
        if os.environ.get("SEC_USER_AGENT"):
            os.environ.setdefault("AMEIVA_SEC_CIKS","1318605,1045810,723125")
            os.environ["AMEIVA_ENABLE_SOURCE_COLLECTION"]="1"
        os.environ["AMEIVA_OPRA_SYMBOLS"]=""
    if sys.version_info[:2] not in ((3,11),(3,12),(3,13)) or struct.calcsize("P")!=8:
        print("Ameiva requires supported 64-bit Python 3.11–3.13.",flush=True);return 1
    root=Path(__file__).resolve().parent
    paths,key=profile(root)
    local=Path(os.environ.get("LOCALAPPDATA",str(Path.home()/".ameiva")))
    envdir=local/"Ameiva"/"environments"/(f"py{sys.version_info.major}{sys.version_info.minor}-"+key)
    py=envdir/("Scripts/python.exe" if os.name=="nt" else "bin/python")
    marker=envdir/"requirements-ready"
    try:
        envdir.mkdir(parents=True,exist_ok=True)
        if args.autonomous and (not py.is_file() or not marker.is_file() or marker.read_text().strip()!=key):
            raise RuntimeError("Existing environment required for R32")
        if not py.is_file():
            print("Creating isolated Ameiva Python environment...",flush=True)
            venv.EnvBuilder(with_pip=True).create(envdir)
        imports="import numpy,pandas,scipy,exchange_calendars,yfinance"
        if any(p.name=="requirements-stream.txt" for p in paths):imports+=",websockets,msgpack"
        if any(p.name=="requirements-moomoo.txt" for p in paths):imports+=",moomoo"
        def smoke():return subprocess.run([str(py),"-c",imports],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode==0
        if not marker.is_file() or marker.read_text().strip()!=key or not smoke():
            if args.autonomous:raise RuntimeError("Dependency verification failed. No installation performed.")
            cmd=[str(py),"-m","pip","install","--disable-pip-version-check"]
            for p in paths:cmd.extend(("-r",str(p)))
            subprocess.run(cmd,check=True)
            subprocess.run([str(py),"-m","pip","check"],check=True)
            if not smoke():raise RuntimeError("dependency import verification failed")
            marker.write_text(key,encoding="ascii")
        print("Starting Ameiva with isolated Python environment.",flush=True)
        return subprocess.call([str(py),"-u",str(root/("astronaut_autonomous.py" if args.autonomous else "start_ameiva.py"))],cwd=root)
    except (OSError,ValueError,RuntimeError,subprocess.CalledProcessError) as e:
        print("Ameiva setup failed:",type(e).__name__,flush=True)
        print("Existing market files and global Python installations were not modified.",flush=True)
        return 1
if __name__=="__main__":raise SystemExit(main())

