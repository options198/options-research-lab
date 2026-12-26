"""Double-click launcher: checks exact local service identity before opening browser."""
import json,sys,subprocess,time,webbrowser,os,socket
from pathlib import Path
from ameiva_build import DESK_REVISION
from urllib.request import build_opener,ProxyHandler
from urllib.error import URLError

WORKSPACE_PORTS = tuple(range(8766, 8791))
def url(port):return "http://127.0.0.1:"+str(port)+"/"
def health(port):
    try:
        with build_opener(ProxyHandler({})).open(url(port)+"healthz",timeout=1) as response:
            data=json.load(response)
            return data
    except (OSError,ValueError,URLError):return {}
def ready(port):
    data=health(port)
    return data.get("service")=="ameiva-terminal" and data.get("status")=="ok" and data.get("release")=="0.5.1-founder-rc1" and data.get("desk_revision")==DESK_REVISION and data.get("python_backend")=="connected" and data.get("modules_ready") is True

def available(port):
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as sock:
        try:sock.bind(("127.0.0.1",port));return True
        except OSError:return False

def select_port():
    """Choose the first free localhost port without disturbing existing processes."""
    return next((port for port in WORKSPACE_PORTS if available(port)),None)

def main():
    root=Path(__file__).resolve().parent
    for port in WORKSPACE_PORTS:
        if not available(port) and ready(port):
            current=health(port)
            needs_local=os.environ.get("AMEIVA_ENABLE_LOCAL_LLM")=="1"
            needs_moomoo=os.environ.get("AMEIVA_MOOMOO_EXISTING_RIGHTS")=="1"
            if (needs_local and current.get("local_model_configured") is not True) or (needs_moomoo and current.get("moomoo_research_configured") is not True):
                print("Existing terminal was started without the requested research settings. Close its launcher normally, then run START_AMEIVA_PREOPEN.bat again.",flush=True)
                return 1
            print("An existing Ameiva Terminal is already running on port "+str(port)+".",flush=True)
            webbrowser.open(url(port))
            return 0
    for port in WORKSPACE_PORTS:
        if not available(port) and health(port).get("service")=="ameiva-terminal":
            print("An older or incomplete Ameiva process is running. Close it yourself before starting this build; no processes were stopped.",flush=True)
            return 1
    port=select_port()
    if port is None:
        print("No free Ameiva workspace port is available in range "+str(WORKSPACE_PORTS[0])+"-"+str(WORKSPACE_PORTS[-1])+".",flush=True)
        print("Existing applications were left untouched. Close an older Ameiva instance or free a local port, then retry.",flush=True)
        return 1
    if port!=WORKSPACE_PORTS[0]:
        print("Default workspace ports are occupied; using available port "+str(port)+".",flush=True)
    data_root=Path(os.environ.get("USERPROFILE",str(Path.home())))
    log=data_root/"ameiva_terminal.log"
    with log.open("a",encoding="utf-8") as output:
        child=subprocess.Popen([sys.executable,"-u",str(root/"noesis_workspace.py"),"--root",str(data_root),"--port",str(port),"--collect-context"],cwd=root,stdout=output,stderr=subprocess.STDOUT)
        for _ in range(25):
            if child.poll() is not None:break
            if ready(port):
                print("Ameiva Terminal is ready. Keep this window open.",flush=True)
                webbrowser.open(url(port))
                try:return child.wait()
                except KeyboardInterrupt:
                    child.terminate()
                    return child.wait()
            time.sleep(1)
        print("Ameiva did not start. See "+str(log),flush=True)
        if child.poll() is None:child.terminate()
        return 1
if __name__=="__main__":raise SystemExit(main())

