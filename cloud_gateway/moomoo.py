"""Moomoo quote-only REST client. No account, order or arbitrary URL access."""
import base64
import hashlib
import json
import os
import re
import secrets
import threading
import time
from urllib.parse import urlencode
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError
from cryptography.hazmat.primitives.serialization import load_pem_private_key
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

HOST = "https://webapi.moomoo.com"
PREFIX = "/api/v1.0/quote"
SYMBOL = re.compile(r"US\.[A-Z0-9.]{1,40}\Z")

class GatewayError(Exception):
    """Only controlled error labels may cross the HTTP boundary."""

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise GatewayError("UNEXPECTED_REDIRECT")

def signing_bytes(ms, method, path, query="", body=b""):
    digest = hashlib.sha256(body).hexdigest() if body else ""
    return "\n".join((str(ms), method.upper(), path, query, digest)).encode("utf-8")

def allowed(method, path):
    return ((method == "POST" and path == PREFIX+"/snapshot") or
            (method == "GET" and (path in (PREFIX+"/permissions", PREFIX+"/quotas/history-kline", PREFIX+"/trading-days") or
             re.fullmatch(PREFIX+r"/US\.[A-Z0-9.]{1,40}/(?:history-kline|option-chain)", path))))

def read_key(value):
    try:
        key = load_pem_private_key(value.replace("\\n", "\n").encode(), password=None)
    except (ValueError, TypeError):
        raise GatewayError("INVALID_ED25519_KEY") from None
    if not isinstance(key, Ed25519PrivateKey):
        raise GatewayError("INVALID_ED25519_KEY")
    return key

class Client:
    def __init__(self, app_key, private_key, transport=None, clock=time.time):
        if not app_key or not private_key:
            raise GatewayError("CREDENTIALS_MISSING")
        self.app_key, self.key = app_key, read_key(private_key)
        self.transport = transport or self._transport
        self.clock = clock
        self.lock = threading.Lock()
        self.next_call = 0
        self.cooldown = 0
    @classmethod
    def from_env(cls):
        return cls(os.getenv("MOOMOO_APP_KEY"), os.getenv("MOOMOO_PRIVATE_KEY"))
    def _transport(self, request):
        with build_opener(NoRedirect()).open(request, timeout=15) as response:
            raw = response.read(8_000_001)
            if len(raw)>8_000_000: raise GatewayError("OVERSIZE_RESPONSE")
            return json.loads(raw)
    def request(self, method, path, params=None, payload=None):
        if not allowed(method,path):
            raise GatewayError("ENDPOINT_NOT_ALLOWED")
        query = urlencode(params or {})
        body = json.dumps(payload, separators=(",",":"), allow_nan=False).encode() if payload is not None else b""
        with self.lock:
            now = time.monotonic()
            if now < self.cooldown: raise GatewayError("RATE_LIMIT_COOLDOWN")
            if now < self.next_call: time.sleep(self.next_call-now)
            self.next_call = time.monotonic()+1.0
            ms = int(self.clock()*1000)
            signature = base64.b64encode(self.key.sign(signing_bytes(ms,method,path,query,body))).decode()
            headers = {"X-Api-Key":self.app_key,"X-Timestamp":str(ms),"X-Nonce":secrets.token_hex(16),
                       "Authorization":signature,"Content-Type":"application/json","Accept":"application/json"}
            req = Request(HOST+path+("?" + query if query else ""), data=body or None, headers=headers, method=method)
            try:
                result = self.transport(req)
            except HTTPError as exc:
                if exc.code == 429:
                    self.cooldown = time.monotonic()+60
                    raise GatewayError("RATE_LIMIT") from None
                raise GatewayError("HTTP_"+str(exc.code)) from None
            except GatewayError: raise
            except Exception: raise GatewayError("TRANSPORT_FAILURE") from None
            if not isinstance(result,dict) or result.get("ret_code") != 0:
                if isinstance(result,dict) and result.get("ret_code") == -11:
                    self.cooldown = time.monotonic()+60
                    raise GatewayError("RATE_LIMIT")
                raise GatewayError("PROVIDER_REJECTED")
            if not isinstance(result.get("data"),dict): raise GatewayError("INVALID_PAYLOAD")
            return result
    def permissions(self): return self.request("GET", PREFIX+"/permissions")["data"]
    def snapshot(self,codes):
        if not 1<=len(codes)<=400 or any(not SYMBOL.fullmatch(x) for x in codes): raise GatewayError("INVALID_SYMBOLS")
        return self.request("POST",PREFIX+"/snapshot",payload={"code_list":codes})
    def chain(self,code,start,end):
        return self.request("GET",PREFIX+"/"+code+"/option-chain",{"start":start,"end":end,"filter_standard":"STANDARD"})
    def history(self,code,end,ktype=2,num=90):
        return self.request("GET",PREFIX+"/"+code+"/history-kline",{"end":end,"ktype":ktype,"num":num,"autype":0,"extended_time":0})
