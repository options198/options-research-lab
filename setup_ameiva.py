"""One-click dependency bootstrap. Isolates dependencies by Python and requirement hash."""
import hashlib,os,struct,subprocess,sys,venv
from pathlib import Path

def profile(root,environ=None):
    env=os.environ if environ is None else environ
    paths=[Path(root)/"requirements.txt"]
    if env.get("AMEIVA_ENABLE_OPTION_STREAM")=="1":paths.append(Path(root)/"requirements-stream.txt")
    if env.get("AMEIVA_MOOMOO_EXISTING_RIGHTS")=="1":paths.append(Path(root)/"requirements-moomoo.txt")
    h=hashlib.sha256()
    for p in paths:h.update(p.name.encode()+b"\0"+p.read_bytes()+b"\0")
    return paths,h.hexdigest()[:20]

def main():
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
        if not py.is_file():
            print("Creating isolated Ameiva Python environment...",flush=True)
            venv.EnvBuilder(with_pip=True).create(envdir)
        imports="import numpy,pandas,scipy,exchange_calendars,yfinance"
        if any(p.name=="requirements-stream.txt" for p in paths):imports+=",websockets,msgpack"
        if any(p.name=="requirements-moomoo.txt" for p in paths):imports+=",moomoo"
        def smoke():return subprocess.run([str(py),"-c",imports],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode==0
        if not marker.is_file() or marker.read_text().strip()!=key or not smoke():
            cmd=[str(py),"-m","pip","install","--disable-pip-version-check"]
            for p in paths:cmd.extend(("-r",str(p)))
            subprocess.run(cmd,check=True)
            subprocess.run([str(py),"-m","pip","check"],check=True)
            if not smoke():raise RuntimeError("dependency import verification failed")
            marker.write_text(key,encoding="ascii")
        print("Starting Ameiva with isolated Python environment.",flush=True)
        return subprocess.call([str(py),"-u",str(root/"start_ameiva.py")],cwd=root)
    except (OSError,ValueError,RuntimeError,subprocess.CalledProcessError) as e:
        print("Ameiva setup failed:",type(e).__name__,flush=True)
        print("Existing market files and global Python installations were not modified.",flush=True)
        return 1
if __name__=="__main__":raise SystemExit(main())

