"""Double-click launcher: checks exact local service identity before opening browser."""
import json,sys,subprocess,time,webbrowser,os,socket
from pathlib import Path
from urllib.request import build_opener,ProxyHandler
from urllib.error import URLError
def url(port):return "http://127.0.0.1:"+str(port)+"/"
def ready(port):
    try:
        with build_opener(ProxyHandler({})).open(url(port)+"healthz",timeout=1) as response:
            data=json.load(response)
            return data.get("service")=="ameiva-terminal" and data.get("status")=="ok" and data.get("release")=="0.5.0-founder-rc1" and data.get("python_backend")=="connected" and data.get("modules_ready") is True
    except (OSError,ValueError,URLError):return False
def available(port):
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as sock:
        try:sock.bind(("127.0.0.1",port));return True
        except OSError:return False

def main():
    root=Path(__file__).resolve().parent
    for port in (8766,8767):
        if ready(port):
            webbrowser.open(url(port))
            return 0
    port=next((p for p in (8766,8767) if available(p)),None)
    if port is None:
        print("Both workspace ports are occupied; existing applications were not stopped.",flush=True)
        return 1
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
