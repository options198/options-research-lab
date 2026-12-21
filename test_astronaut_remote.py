import unittest,threading,time,os
from datetime import datetime,timedelta
from unittest.mock import patch
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from astronaut_remote import identity,private_handler
from astronaut_desk import Desk
from astronaut_alerts import candidates,notify
import ameiva_ollama_r26 as llm

class Remote(unittest.TestCase):
    def test_owner(self):
        s=dict(Self=dict(UserID=1,DNSName="pc.test.ts.net.",Online=True),User={"1":dict(LoginName="me")},BackendState="Running")
        self.assertEqual(identity(s),("pc.test.ts.net:8443","me"))
        s["Self"]["Online"]=False
        with self.assertRaises(ValueError):identity(s)

    def test_pair(self):
        srv=ThreadingHTTPServer(("127.0.0.1",0),private_handler(Desk))
        srv.owner="me"
        srv.scheme="https"
        srv.local="pc.test.ts.net:8443"
        srv.key="secret"
        srv.until=0
        srv.pin="single"
        srv.private=True
        srv.expiry=time.time()+900
        srv.lock=threading.Lock()
        threading.Thread(target=srv.serve_forever,daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        def send(path="/",owner="me",cookie="",origin="https://"+srv.local):
            c=HTTPConnection(*srv.server_address,timeout=3)
            c.request("POST" if path=="/pair" else "GET",path,"code=single" if path=="/pair" else None,
                      {"Origin":origin,"Cookie":cookie,"Tailscale-User-Login":owner})
            r=c.getresponse()
            r.read()
            c.close()
            return r
        self.assertEqual(send(owner="other").status,403)
        self.assertEqual(send("/state").status,403)
        self.assertEqual(send("/pair",origin="https://other").status,403)
        r=send("/pair")
        self.assertEqual(r.status,303)
        self.assertIn("Secure; HttpOnly; SameSite=Strict",r.getheader("Set-Cookie"))
        cookie=r.getheader("Set-Cookie").split(";")[0]
        self.assertEqual(send("/pair").status,403)
        self.assertEqual(send(cookie=cookie).status,200)
        self.assertEqual(send(owner="other",cookie=cookie).status,403)
        srv.until=0
        self.assertEqual(send("/state",cookie=cookie).status,403)

    def test_ports(self):
        with patch.dict(os.environ,ASTRONAUT_LOCAL_PORT="bad"):
            with self.assertRaises(ValueError):llm.request("/api/tags")
        with self.assertRaises(ValueError):notify("invalid")

    def test_screen(self):
        t=datetime.fromisoformat("2026-12-21T12:50:03-05:00")
        ts=t.isoformat()
        bars=[[(t-timedelta(minutes=5*i,seconds=3)).isoformat(),100,101,99,100,100] for i in reversed(range(6))]
        bars[-2][2:]=[102,99,102,180]
        opt=dict(contract="US.AMD261224C102000",bid=2,ask=2.05,bid_time=ts,ask_time=ts,
                 estimate=dict(samples=121,ev=50,days=2,cost=1),greeks=dict(asof=ts,delta=.5,implied_volatility=40))
        row=dict(bars=bars,quote=dict(provider_time=ts,price=102),momentum=.7,forecast={"valid":True},window_vwap=100,call=opt)
        data=dict(phase="REGULAR",rows=dict(AMD=row,QQQ=dict(momentum=.4,quote=dict(provider_time=ts))))
        self.assertEqual(candidates(data,t)[0]["risk"],206)
        self.assertFalse(candidates(data,t+timedelta(seconds=16)))
        self.assertFalse(candidates(dict(data,phase="CLOSED"),t))
        for d,k,v in [(opt,"bid",1),(opt["estimate"],"ev",2),(opt["greeks"],"implied_volatility",0),
                      (data["rows"]["QQQ"],"momentum",-.4),(row,"forecast",None),(opt,"contract","US.QQQ261224C102000")]:
            with patch.dict(d,{k:v}):self.assertFalse(candidates(data,t))
        row["put"]=dict(opt,contract="US.AMD261224P098000",greeks=dict(opt["greeks"],delta=-.5))
        bars[-2][2:]=[101,98,98,180]
        row["quote"]["price"]=98
        row["momentum"]=data["rows"]["QQQ"]["momentum"]=-.7
        self.assertEqual(candidates(data,t)[0]["side"],"put")

    def test_reminder(self):
        import astronaut_alerts as alerts
        with patch.dict(os.environ,ASTRONAUT_NOTIFY_TOPIC="a"*48),patch.object(alerts,"_test_after",0),patch.object(alerts,"build_opener") as op:
            op.return_value.open.return_value.__enter__.return_value.status=200
            self.assertIn("Accepted",alerts.test_delivery())
            self.assertIn("Wait",alerts.test_delivery())
            op.return_value.open.assert_called_once()
            req=op.return_value.open.call_args.args[0]
            self.assertEqual(req.data,b"Astronaut notification test. No market signal.")
            self.assertEqual(req.full_url,"https://ntfy.sh/"+"a"*48)

    def test_model_compat(self):
        def reply(path,body,timeout):
            if body["format"]!="json":raise llm.HTTPError(path,400,"schema",{},None)
            self.assertNotIn("think",body)
            return dict(done=True,message=dict(content='{"status":"READY"}'))
        self.assertEqual(llm.chat("check",{},{},reply,json_compat=True)["status"],"READY")
