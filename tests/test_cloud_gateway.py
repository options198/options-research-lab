import base64, hashlib, json, os, tempfile, unittest, threading, urllib.request
from datetime import datetime,timezone
from urllib.parse import urlsplit
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PrivateFormat, NoEncryption
from cloud_gateway.moomoo import Client, GatewayError, PREFIX, signing_bytes
from cloud_gateway.service import (CODES, observation, scan_result, daily_stats, current_session, cached_receipt, Archive, Gateway, handler)
from http.server import ThreadingHTTPServer

AT=datetime(2026,12,24,16,0,tzinfo=timezone.utc)
def row(code="US.QQQ",price=100,age=1):
    return {"code":code,"last_price":price,"prev_close_price":99,"open_price":98,"volume":1000,"avg_price":99.5,
            "update_time":int((AT.timestamp()-age)*1000),"data_date":"2026-12-24","bid_price":99,"ask_price":101}
class TestGateway(unittest.TestCase):
    def client(self,resp=None):
        key=Ed25519PrivateKey.generate()
        pem=key.private_bytes(Encoding.PEM,PrivateFormat.PKCS8,NoEncryption()).decode()
        def transport(req):
            u=urlsplit(req.full_url); h={k.lower():v for k,v in req.header_items()}
            actual=signing_bytes(h["x-timestamp"],req.method,u.path,u.query,req.data or b"")
            key.public_key().verify(base64.b64decode(h["authorization"]), actual)
            self.assertLessEqual(len(h["x-nonce"]),64)
            self.assertEqual(h["x-api-key"],"TEST")
            return resp if resp is not None else {"ret_code":0,"data":{"snapshot_list":[]}}
        return Client("TEST",pem,transport=transport,clock=lambda:1782357937)
    def test_documented_get(self):
        self.assertEqual(signing_bytes(1782357937000,"GET",PREFIX+"/trading-days","market=HK&start=2025-12-22&end=2025-12-26"),
          b"1782357937000\nGET\n/api/v1.0/quote/trading-days\nmarket=HK&start=2025-12-22&end=2025-12-26\n")
        self.client().request("GET",PREFIX+"/trading-days",{"market":"HK"})
    def test_post_signs_exact_bytes(self):
        self.client().snapshot(["US.QQQ","US.SPY"])
        self.assertTrue(signing_bytes(1,"POST",PREFIX+"/snapshot","",b'{}').endswith(hashlib.sha256(b'{}').hexdigest().encode()))
    def test_read_only(self):
        c=self.client()
        for method,path in [("POST","/api/v1/trade/orders"),("DELETE",PREFIX+"/snapshot"),("GET",PREFIX+"/US.QQQ/../trade")]:
            with self.assertRaises(GatewayError): c.request(method,path)
    def test_provider_error(self):
        with self.assertRaisesRegex(GatewayError,"PROVIDER_REJECTED"): self.client({"ret_code":-7}).permissions()
    def test_rate_limit(self):
        c=self.client({"ret_code":-11})
        with self.assertRaisesRegex(GatewayError,"RATE_LIMIT"): c.permissions()
        with self.assertRaisesRegex(GatewayError,"RATE_LIMIT_COOLDOWN"): c.permissions()
    def test_universe_and_partial(self):
        self.assertEqual(len(CODES),47)
        out=scan_result({"data":{"snapshot_list":[row()]}},AT,current_session(AT))
        self.assertEqual(out["observed"],1); self.assertEqual(len(out["missing"]),46)
        self.assertEqual(out["breadth"]["status"],"INSUFFICIENT")
        self.assertEqual(out["decision"],"PASS")
    def test_full_breadth(self):
        out=scan_result({"data":{"snapshot_list":[row(c) for c in CODES]}},AT,current_session(AT))
        self.assertEqual(out["breadth"]["advancing"],47)
        self.assertFalse(out["rows"][0]["executable_quote"])
        self.assertEqual(cached_receipt(out,30)["fresh"],0)
    def test_stale_future_and_bad_spread(self):
        for age,want in [(1,"FRESH_PROVIDER_SNAPSHOT"),(20,"STALE_OR_SESSION_MISMATCH"),(-1,"MISSING_OR_INVALID")]:
            self.assertEqual(observation(row(age=age),AT,current_session(AT))["status"],want)
        r=row();r["bid_price"]=102
        self.assertIsNone(observation(r,AT,current_session(AT))["spread_fraction"])
    def test_early_close_and_holiday(self):
        for t in [datetime(2026,12,24,18,1,tzinfo=timezone.utc),datetime(2026,12,25,16,tzinfo=timezone.utc),datetime(2026,12,26,16,tzinfo=timezone.utc)]:
            self.assertNotEqual(current_session(t)["state"],"REGULAR")
            self.assertEqual(observation(row(),t,current_session(t))["status"],"OUTSIDE_REGULAR_SNAPSHOT")
    def test_daily_excludes_unfinished(self):
        b={"date":20261224,"open":99,"high":101,"low":98,"close":100,"volume":5}
        self.assertEqual(daily_stats([b],AT)["completed_bars"],0)
        self.assertEqual(daily_stats([b],datetime(2026,12,24,19,tzinfo=timezone.utc))["completed_bars"],1)
    def test_archive(self):
        with tempfile.TemporaryDirectory() as d:
            a=Archive(d+"/x.sqlite");a.save("scan",{"decision":"PASS"})
            import sqlite3
            with sqlite3.connect(a.path) as db: self.assertEqual(db.execute("select count(*) from receipts").fetchone()[0],1)
    def test_server_auth(self):
        token="x"*32
        server=ThreadingHTTPServer(("127.0.0.1",0),handler(Gateway(self.client()),token))
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            base="http://127.0.0.1:"+str(server.server_port)
            with urllib.request.urlopen(base+"/healthz") as r: self.assertFalse(json.load(r)["data_authenticated"])
            with self.assertRaises(urllib.error.HTTPError) as e: urllib.request.urlopen(base+"/api/scan")
            self.assertEqual(e.exception.code,401)
            with urllib.request.urlopen(urllib.request.Request(base+"/api/permissions",headers={"Authorization":"Bearer "+token})) as r:
                self.assertEqual(json.load(r)["decision"],"PASS")
        finally: server.shutdown();server.server_close();thread.join()
if __name__=="__main__": unittest.main()
