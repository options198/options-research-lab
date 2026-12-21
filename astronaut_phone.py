"""Optional private-network HTTPS pairing. No broker ports forwarded."""
import os,ssl,threading,tempfile,subprocess,ipaddress,secrets,hashlib,time,shutil
from http.server import ThreadingHTTPServer
from http.cookies import SimpleCookie
from pathlib import Path
from urllib.parse import parse_qs

def handler(base):
    class Phone(base):
        def authorized(self):
            if self.headers.get("Host")!=self.server.local:return False
            cookie=SimpleCookie(self.headers.get("Cookie","")).get("__Host-desk")
            return bool(cookie and time.time()<self.server.until and secrets.compare_digest(cookie.value,self.server.key))
        def do_GET(self):
            if self.authorized():return super().do_GET()
            if self.path!="/" or self.headers.get("Host")!=self.server.local:return self.send_error(403)
            if getattr(self.server,"private",False):
                return self.send(b"""<meta name=viewport content="width=device-width,initial-scale=1"><body style="background:#091627;color:white;font:17px system-ui;padding:8%"><h2>Astronaut</h2>Private network verified. Enter the code displayed on your PC.<form action=/pair method=post><input style="font-size:18px" name=code type=password required placeholder="Pairing code"><button>Pair phone</button></form>""","text/html")
            self.send(b"""<meta name=viewport content="width=device-width,initial-scale=1"><body style="background:#091627;color:white;font:17px system-ui;padding:8%"><h2>Astronaut</h2>Check the certificate fingerprint on your PC before pairing.<form action=/pair method=post><input style="font-size:18px" name=code type=password required placeholder="PC pairing code"><button>Pair phone</button></form>""","text/html")
        def do_POST(self):
            srv=self.server
            if self.headers.get("Host")!=srv.local or self.headers.get("Origin")!="https://"+srv.local:
                return self.send_error(403)
            if self.path!="/pair":
                if not self.authorized():return self.send_error(403)
                return super().do_POST()
            try:
                n=int(self.headers.get("Content-Length","0"))
                if not 0<n<=128:return self.send_error(400)
                value=parse_qs(self.rfile.read(n).decode("ascii"))["code"][0]
            except (ValueError,KeyError):return self.send_error(400)
            with srv.lock:
                if not srv.pin or time.time()>srv.expiry or not secrets.compare_digest(value.encode(),srv.pin.encode()):
                    return self.send_error(403)
                srv.pin=None
                srv.until=time.time()+43200
            self.send_response(303)
            self.send_header("Set-Cookie","__Host-desk="+srv.key+"; Secure; HttpOnly; SameSite=Strict; Path=/; Max-Age=43200")
            self.send_header("Location","/")
            self.end_headers()
    return Phone

def serve_phone(base,ip,port=8788):
    addr=ipaddress.IPv4Address(ip)
    if not addr.is_loopback and not any(addr in ipaddress.ip_network(net) for net in ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16")):
        raise ValueError("Private IPv4 required")
    exe=Path(os.environ.get("ProgramFiles",""))/"Git"/"usr"/"bin"/"openssl.exe"
    if not exe.is_file():exe=shutil.which("openssl")
    if not exe:raise RuntimeError("Git OpenSSL unavailable")
    context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version=ssl.TLSVersion.TLSv1_2
    with tempfile.TemporaryDirectory() as folder:
        cert,key=Path(folder)/"cert.pem",Path(folder)/"key.pem"
        subprocess.run([str(exe),"req","-x509","-nodes","-newkey","rsa:2048","-days","2","-subj","/CN=Astronaut","-addext","subjectAltName=IP:"+str(addr),"-out",str(cert),"-keyout",str(key)],check=True,capture_output=True,timeout=20)
        context.load_cert_chain(cert,key)
        fingerprint=hashlib.sha256(ssl.PEM_cert_to_DER_cert(cert.read_text())).hexdigest()
    srv=ThreadingHTTPServer((str(addr),port),handler(base))
    srv.local=str(addr)+":"+str(srv.server_port)
    srv.scheme="https"
    srv.lock=threading.Lock()
    srv.key=secrets.token_urlsafe(32)
    srv.pin=secrets.token_hex(8)
    srv.expiry=time.time()+900
    srv.until=0
    srv.socket=context.wrap_socket(srv.socket,server_side=True,do_handshake_on_connect=False)
    threading.Thread(target=srv.serve_forever,daemon=True).start()
    print("PHONE https://"+srv.local+"/\nVerify SHA256",fingerprint,"\nPrivate single-use code (15 min):",srv.pin,flush=True)
    return srv
