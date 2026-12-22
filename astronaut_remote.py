"""Private tailnet proxy. Only a matching Serve user and paired browser can access data."""
import json,os,subprocess,threading,secrets,time,re,shutil,atexit
from pathlib import Path
from http.server import ThreadingHTTPServer
from astronaut_phone import handler


def identity(status):
    device=status["Self"]
    name=device["DNSName"].rstrip(".").lower()
    owner=status["User"][str(device["UserID"])]["LoginName"]
    if (status["BackendState"]!="Running" or not owner or not device.get("Online",False)
            or not re.fullmatch(r"[a-z0-9-]+[.][a-z0-9.-]+[.]ts[.]net",name)):
        raise ValueError("Sign in with a personal Tailscale account")
    return name+":8443",owner


def private_handler(base):
    class Private(handler(base)):
        def handle_one_request(self):
            self.connection.settimeout(15)
            return super().handle_one_request()
        def parse_request(self):
            if not super().parse_request():return False
            if self.headers.get_all("Tailscale-User-Login")!=[self.server.owner]:
                self.send_error(403)
                return False
            self.headers["X-Astronaut-Private"]="yes"
            del self.headers["Host"]
            self.headers["Host"]=self.server.local
            return True
    return Private


def start(base):
    exe=shutil.which("tailscale.exe") or str(Path(os.environ.get("ProgramFiles",""))/"Tailscale"/"tailscale.exe")
    def query(*args):
        return json.loads(subprocess.check_output([exe,*args],timeout=10))
    host,owner=identity(query("status","--json"))
    settings=query("serve","status","--json") or {}
    if "8443" in (settings.get("TCP") or {}) or (settings.get("AllowFunnel") or {}).get(host):
        raise ValueError("Port 8443 already configured. Existing settings preserved.")
    srv=ThreadingHTTPServer(("127.0.0.1",0),private_handler(base))
    srv.local,srv.owner,srv.scheme=host,owner,"https"
    srv.lock=threading.Lock()
    srv.key=secrets.token_urlsafe(32)
    srv.pin=secrets.token_hex(8)
    srv.expiry=time.time()+900
    srv.until=0
    srv.private=True
    proc=subprocess.Popen([exe,"serve","--https=8443","http://127.0.0.1:"+str(srv.server_port)],stdin=subprocess.DEVNULL)
    def stop():
        if proc.poll() is None:proc.terminate()
    atexit.register(stop)
    threading.Thread(target=srv.serve_forever,daemon=True).start()
    print("Private iPhone address: https://"+host+"/\nSingle-use pairing code (15 minutes):",srv.pin,flush=True)
    def watch():
        while proc.poll() is None:
            time.sleep(5)
            with srv.lock:
                if time.time()>max(srv.until,srv.expiry):
                    srv.key=secrets.token_urlsafe(32)
                    srv.pin=secrets.token_hex(8)
                    srv.expiry=time.time()+900
                    print("New private pairing code (15 minutes):",srv.pin,flush=True)
        srv.shutdown()
        srv.server_close()
        print("Tailscale Serve stopped. No remote connection.",flush=True)
    threading.Thread(target=watch,daemon=True).start()
    return srv
