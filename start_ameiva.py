"""Double-click launcher: checks exact local service identity before opening browser."""
import json,sys,subprocess,time,webbrowser,os
from pathlib import Path
from urllib.request import build_opener,ProxyHandler
from urllib.error import URLError
URL="http://127.0.0.1:8766/"
def ready():
    try:
        with build_opener(ProxyHandler({})).open(URL+"healthz",timeout=1) as response:
            data=json.load(response)
            return data.get("service")=="ameiva-terminal" and data.get("status")=="ok"
    except (OSError,ValueError,URLError):return False
def main():
    root=Path(__file__).resolve().parent
    if ready():
        webbrowser.open(URL)
        return 0
    data_root=Path(os.environ.get("USERPROFILE",str(Path.home())))
    log=data_root/"ameiva_terminal.log"
    with log.open("a",encoding="utf-8") as output:
        child=subprocess.Popen([sys.executable,"-u",str(root/"noesis_workspace.py"),"--root",str(data_root),"--port","8766","--collect-context"],cwd=root,stdout=output,stderr=subprocess.STDOUT)
        for _ in range(25):
            if child.poll() is not None:break
            if ready():
                print("Ameiva Terminal is ready. Keep this window open.",flush=True)
                webbrowser.open(URL)
                try:return child.wait()
                except KeyboardInterrupt:
                    child.terminate()
                    return child.wait()
            time.sleep(1)
        print("Ameiva did not start. See "+str(log),flush=True)
        if child.poll() is None:child.terminate()
        return 1
if __name__=="__main__":raise SystemExit(main())
