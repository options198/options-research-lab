"""Apply pinned in-place release to the existing R31 checkout only."""
import os,sys,time,subprocess as sp,json
from pathlib import Path
from urllib.request import build_opener,ProxyHandler
root=Path.cwd()
stop=Path.home()/'astronaut_autonomous.stop'
def git(*args):return sp.check_output(['git',*args],text=True).strip()
def active():
    cmd="""$ErrorActionPreference='Stop'; @(Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -and $_.CommandLine.Contains($env:ASTRO_ROOT) -and $_.CommandLine -match 'astronaut_boot.py.*(worker|tape)|astronaut_autonomous.py|setup_ameiva.py|noesis_workspace.py' }).Count"""
    return int(sp.check_output(['powershell.exe','-NoProfile','-Command',cmd],text=True))
def main(target):
    os.environ['ASTRO_ROOT']=str(root)
    old=git('rev-parse','HEAD')
    if old not in ('8436f8fddcc0a1608ac883583d2beea64f11f92c','a596a8ed5d6be376f5a73a8d9322671a6973def4','4ddc9707e2be288e1fcabc85fc9d63e7ba4b7f77','caf475c91591195aad98c20184c9289bfc496b8c',target) or git('status','--porcelain','--untracked-files=no'):raise SystemExit('Unexpected revision or edits. No changes.')
    sys.path.insert(0,str(root))
    from setup_ameiva import profile
    key=profile(root,{'AMEIVA_MOOMOO_EXISTING_RIGHTS':'1'})[1]
    env=Path(os.environ['LOCALAPPDATA'])/'Ameiva'/'environments'/('py313-'+key)
    if (env/'requirements-ready').read_text().strip()!=key:raise SystemExit('Existing environment mismatch')
    py=env/'Scripts/python.exe'
    sp.run([str(py),'-c','import numpy,pandas,scipy,exchange_calendars,yfinance,moomoo'],check=True)
    import tempfile, zipfile
    logs=Path.home()/'AstronautData'
    logs.mkdir(exist_ok=True)
    logfile=logs/'update-tests.log'
    with tempfile.TemporaryDirectory() as tmp:
        archive=Path(tmp)/'stage.zip'
        sp.run(['git','archive','--format=zip','-o',str(archive),target],check=True)
        stage=Path(tmp)/'stage'
        with zipfile.ZipFile(archive) as z:z.extractall(stage)
        tests=sp.run([str(py),'-B','-m','unittest','-v','test_feeds_r32','test_r31_repair','test_brief_r33','test_r34'],cwd=stage,stdout=sp.PIPE,stderr=sp.STDOUT)
        logfile.write_bytes(tests.stdout)
        print(tests.stdout.decode(errors='replace'),flush=True)
        if tests.returncode:raise SystemExit('Preflight failed. Running desk unchanged. See '+str(logfile))
    active()
    print('Existing dependencies OK. Waiting for graceful stop...',flush=True)
    stop.touch()
    try:
        for _ in range(90):
            if not active():break
            time.sleep(2)
        else:raise SystemExit('Worker still active. Update cancelled.')
        git('checkout','--detach',target)
        try:sp.run([str(py),'-m','py_compile','astronaut_boot.py','astronaut_feeds_r32.py','noesis_workspace.py'],check=True)
        except Exception:
            git('checkout','--detach',old)
            stop.unlink(missing_ok=True)
            sp.run([sys.executable,'astronaut_boot.py'])
            raise
    finally:stop.unlink(missing_ok=True)
    sp.run([sys.executable,'-u','astronaut_boot.py'],check=True)
    for i in range(41):
        s=json.loads((Path.home()/'astronaut_autonomous_status.json').read_text())
        port=s['port']
        if port not in range(8766,8791):raise ValueError('Invalid local port')
        with build_opener(ProxyHandler({})).open(f'http://127.0.0.1:{port}/api/feed-check',timeout=10) as f:r=json.load(f)
        if not i:print(json.dumps(r,indent=2),flush=True)
        if r.get('option_history',{}).get('last_success') and r.get('issuer_news',{}).get('last_success') and r['history'].get('recent_check') and (r['qwen'].get('result') or {}).get('market_inference'):break
        if i%5==0:print('Qwen:',(r['qwen'].get('result') or {}).get('status'),r['qwen'].get('state'),flush=True)
        time.sleep(6)
    print(json.dumps(r,indent=2))
    log=Path.home()/'AstronautData'/'tape.log'
    if log.exists():
        with log.open('rb') as f:
            f.seek(max(0,log.stat().st_size-1200))
            print(f.read().decode(errors='replace')[-800:])
if __name__=='__main__':main(sys.argv[1])
