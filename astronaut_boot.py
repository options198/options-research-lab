"""Private Windows research bootstrap. No orders or paid activations."""
import sys,os,subprocess as sp,time,json,sqlite3,threading,math,webbrowser
from pathlib import Path
from urllib.request import build_opener,ProxyHandler
from datetime import datetime,timezone
ROOT=Path(__file__).resolve().parent
DATA=Path.home()/'AstronautData'
TASK='Astronaut Options Intelligence Research'
def record(db,rows,received):
    values=[]
    for r in rows:
        try:
            symbol=r['code']
            price=float(r['price'])
            seq=str(r['sequence'])
            stamp=str(r['time'])
            vol=int(r['volume'])
            if symbol not in ('US.SPY','US.QQQ') or not seq.isdigit() or not math.isfinite(price) or price<=0 or vol<=0:continue
            datetime.fromisoformat(stamp)
            values.append((symbol,stamp,seq,price,vol,received,str(r.get('push_data_type','unknown'))))
        except (ValueError,KeyError,TypeError,OverflowError):continue
    with db:db.executemany('insert or ignore into trades values(?,?,?,?,?,?,?)',values)
def database(path):
    db=sqlite3.connect(path,check_same_thread=False)
    db.execute('create table if not exists trades(symbol,provider_time,sequence,price,volume,received_ns,push_type,primary key(symbol,provider_time,sequence))')
    return db
def tape():
    import moomoo as m
    from queue import Queue,Full,Empty
    q=Queue(2000)
    class Handler(m.TickerHandlerBase):
        def on_recv_rsp(self,rsp):
            at=time.time_ns()
            ret,data=super().on_recv_rsp(rsp)
            if ret==m.RET_OK:
                try:q.put_nowait((data.to_dict('records'),at))
                except Full:print('Gap: queue full',flush=True)
            return ret,data
    db=database(DATA/'trades.sqlite')
    while True:
        ctx=None
        try:
            ctx=m.OpenQuoteContext(host='127.0.0.1',port=11111)
            ctx.set_handler(Handler())
            ret,msg=ctx.subscribe(['US.SPY','US.QQQ'],[m.SubType.TICKER],subscribe_push=True)
            if ret!=m.RET_OK:raise RuntimeError(str(msg)[:200])
            print('Subscribed. Awaiting trades.',flush=True)
            while True:
                try:record(db,*q.get(timeout=30))
                except Empty:
                    if ctx.get_global_state()[0]!=m.RET_OK:raise RuntimeError('Gateway offline')
                if (DATA/'trades.sqlite').stat().st_size>1024**3:
                    print('Capture paused at 1 GiB',flush=True);return
        except Exception as e:print(datetime.now(),type(e).__name__,str(e)[:220],flush=True)
        finally:
            if ctx:ctx.close()
        time.sleep(60)
def worker():
    from setup_ameiva import profile
    key=profile(ROOT,{'AMEIVA_MOOMOO_EXISTING_RIGHTS':'1'})[1]
    env=Path(os.environ['LOCALAPPDATA'])/'Ameiva'/'environments'/('py313-'+key)
    with (DATA/'setup.log').open('a') as log,(DATA/'tape.log').open('a') as tl:
        attempt=0
        while not (Path.home()/'astronaut_autonomous.stop').exists():
            attempt+=1
            print(datetime.now(),"starting setup attempt",attempt,file=log,flush=True)
            p=sp.Popen([sys.executable,'-u',str(ROOT/'setup_ameiva.py'),'--autonomous','--existing-moomoo-rights','--local-model'],stdout=log,stderr=sp.STDOUT,cwd=ROOT)
            child=None
            try:
                while p.poll() is None:
                    if child is not None and child.poll() is not None and child.returncode!=0:
                        print(datetime.now(),"recorder exited",child.returncode,file=tl,flush=True)
                        child=None
                        time.sleep(15)
                    if child is None and (env/'requirements-ready').exists() and ready():
                        child=sp.Popen([str(env/'Scripts/python.exe'),'-u',str(Path(__file__).resolve()),'tape'],stdout=tl,stderr=sp.STDOUT)
                    time.sleep(5)
            finally:
                if child and child.poll() is None:child.terminate();child.wait()
            if p.returncode==0 or (Path.home()/'astronaut_autonomous.stop').exists():return
            print(datetime.now(),"setup exit",p.returncode,file=log,flush=True)
            for _ in range(min(120,10*attempt)):
                if (Path.home()/"astronaut_autonomous.stop").exists():return
                time.sleep(1)
def ready():
    try:
        s=json.loads((Path.home()/'astronaut_autonomous_status.json').read_text())
        age=(datetime.now(timezone.utc)-datetime.fromisoformat(s['reported_at'])).total_seconds()
        if s['state']=='RUNNING' and s['execution_authorized'] is False and s['port'] in range(8766,8791) and 0<=age<60:
            url='http://127.0.0.1:'+str(s['port'])
            with build_opener(ProxyHandler({})).open(url+'/healthz',timeout=3) as f:h=json.load(f)
            if h.get('service')=='ameiva-terminal' and h.get('desk_revision')==__import__('ameiva_build').DESK_REVISION and h.get('modules_ready') is True:return url
    except (OSError,ValueError,TypeError,KeyError):pass
INSTALL=r"""
$ErrorActionPreference='Stop'
$name='Astronaut Options Intelligence Research'
$root=$env:ASTRO_ROOT
$exe=$env:ASTRO_EXE
$arg='-u "' + $root + '\astronaut_boot.py" worker'
$link=Join-Path ([Environment]::GetFolderPath('Startup')) 'Astronaut Research R31.lnk'
try {
 $tasks=@(Get-ScheduledTask -TaskPath '\' -ErrorAction Stop | Where-Object {$_.TaskName -eq $name})
} catch { Write-Warning $_; $tasks=@(); $fallback=$true }
if ($tasks.Count -gt 0) {
 if ($tasks[0].Actions.WorkingDirectory -ne $root) {throw 'Existing Astronaut installation preserved. Check its task path.'}
 if ($tasks[0].State -eq 'Running') {return}
}
if (!(Test-Path -LiteralPath $link) -and !$fallback) {
 try {
  $who=[System.Security.Principal.WindowsIdentity]::GetCurrent().Name
  $action=New-ScheduledTaskAction -Execute $exe -Argument $arg -WorkingDirectory $root
  $trigger=New-ScheduledTaskTrigger -AtLogOn -User $who
  $settings=New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 2)
  Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Settings $settings -User $who -RunLevel Limited -Force | Out-Null
 } catch {Write-Warning $_; if($tasks.Count){throw}; $fallback=$true}
 if (!$fallback) {Start-ScheduledTask -TaskName $name; return}
}
$sh=New-Object -ComObject WScript.Shell
$l=$sh.CreateShortcut($link)
$l.TargetPath=$exe
$l.Arguments=$arg
$l.WorkingDirectory=$root
$l.WindowStyle=7
$l.Save()
Start-Process -FilePath $exe -ArgumentList $arg -WorkingDirectory $root -WindowStyle Minimized
"""
def install():
    print('Logs:',DATA,flush=True)
    if not ready():
        (Path.home()/"astronaut_autonomous.stop").unlink(missing_ok=True)
        os.environ.update(ASTRO_ROOT=str(ROOT),ASTRO_EXE=sys.executable)
        sp.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',INSTALL],check=True)
    else:print('Active R30 terminal preserved. No replacement or new startup registered.')
    for _ in range(225):
        url=ready()
        if url:
            print(url,flush=True)
            webbrowser.open(url)
            with build_opener(ProxyHandler({})).open(url+'/api/data-readiness',timeout=15) as f:d=json.load(f)
            for row in d['components']:print(row['name'],row['status'],row.get('recent_core',''))
            print('Research only. Check tape.log for subscription errors. No verified execution.')
            return
        if _%5==0:print("Waiting for backend",_*4,"seconds",flush=True)
        time.sleep(4)
    raise SystemExit('No confirmed heartbeat. Inspect '+str(DATA/'setup.log'))
if __name__=='__main__':
    DATA.mkdir(exist_ok=True)
    mode=sys.argv[1] if len(sys.argv)>1 else 'install'
    if mode=='worker':
        import msvcrt
        lock=(DATA/'worker.lock').open('a+b')
        lock.seek(0)
        msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        with (DATA/"worker.log").open("a") as out:
            import traceback
            try:worker()
            except Exception:
                traceback.print_exc(file=out)
                raise
    elif mode=='tape':tape()
    else:install()

