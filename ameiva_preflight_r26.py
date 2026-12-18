"""Read-only pre-open check against the existing local OpenD account."""
import os
from datetime import datetime,timezone,timedelta

def moomoo(context_factory=None,at=None,subtype=None):
    if os.environ.get("AMEIVA_MOOMOO_EXISTING_RIGHTS")!="1":return {"status":"OPT_IN_REQUIRED"}
    from ameiva_integrity import session_class,ET
    at=at or datetime.now(timezone.utc)
    if session_class(at)=="REGULAR":return {"status":"REGULAR_SESSION_USE_CAPTURE_WORKER"}
    q=None
    base={"checked_at":at.isoformat(),"exchange_quote_verified":False,"execution_authorized":False}
    try:
        if context_factory is None:
            from moomoo import OpenQuoteContext
            context_factory=lambda:OpenQuoteContext(host="127.0.0.1",port=11111)
        q=context_factory()
        ret,global_state=q.get_global_state()
        if ret!=0 or global_state.get("qot_logined") is not True:return dict(base,status="QUOTE_LOGIN_NOT_READY")
        day=at.astimezone(ET).date()
        ret,chain=q.get_option_chain("US.SPY",start=day.isoformat(),end=(day+timedelta(days=7)).isoformat())
        if ret!=0 or chain.empty:return dict(base,status="OPTION_CHAIN_UNAVAILABLE",quote_login=True)
        from ameiva_moomoo_capture_r3 import normalize
        import re
        code=next((str(c) for c in chain["code"] if re.fullmatch(r"US\.[A-Z0-9.]{1,40}",str(c))),None)
        if not code:return dict(base,status="NO_VALID_DISCOVERED_CODE",quote_login=True)
        if subtype is None:
            from moomoo import SubType
            subtype=SubType.ORDER_BOOK
        ret,_=q.subscribe([code],[subtype],subscribe_push=False)
        if ret!=0:return dict(base,status="ORDER_BOOK_SUBSCRIPTION_DENIED",quote_login=True,contracts=len(chain))
        ret,book=q.get_order_book(code,num=1)
        if ret!=0:return dict(base,status="ORDER_BOOK_UNAVAILABLE",quote_login=True,contracts=len(chain))
        observed=normalize(dict(book,code=code),datetime.now(timezone.utc).isoformat())
        return dict(base,status="BOOK_RETURNED_INCOMPLETE" if observed["flags"] else "BOOK_RETURNED_RESEARCH_ONLY",quote_login=True,market_state=str(global_state.get("market_us")),
                    contracts=len(chain),book=observed,limitation="Off-session book may be stale. Regular-session capture not yet proven.")
    except Exception as exc:return dict(base,status="OPEND_OR_SDK_UNAVAILABLE",error=type(exc).__name__)
    finally:
        if q is not None:q.close()

def opra_config():
    # No authenticated requests by default. Existing stream worker supports explicit OPRA only.
    keys=bool(os.environ.get("APCA_API_KEY_ID") and os.environ.get("APCA_API_SECRET_KEY"))
    enabled=os.environ.get("AMEIVA_ENABLE_OPTION_STREAM")=="1"
    feed=os.environ.get("AMEIVA_OPTION_STREAM_FEED","indicative")
    approved=os.environ.get("AMEIVA_OPTION_STREAM_EXISTING_RIGHTS")=="1" and os.environ.get("AMEIVA_OPRA_COLLECTION_APPROVED")=="1"
    return {"status":("INDICATIVE_NOT_OPRA" if enabled and feed!="opra" else "STREAM_CONFIGURED_ENTITLEMENT_UNVERIFIED" if keys and enabled and approved else "OPRA_PREPARED_NOT_ACTIVATED"),
            "credentials_present":keys,"stream_enabled":enabled,"required_feed":"opra","indicative_accepted":False,
            "entitlement_verified":False,"execution_authorized":False}

def opra_sample(transport=None,at=None):
    """Explicitly opt-in, bounded, read-only actual OPRA request. No indicative fallback."""
    import json,re,math
    from urllib.request import Request,build_opener,ProxyHandler,HTTPRedirectHandler
    from urllib.error import HTTPError
    from urllib.parse import urlencode
    base=opra_config()
    if (base["status"]!="STREAM_CONFIGURED_ENTITLEMENT_UNVERIFIED" or
            os.environ.get("AMEIVA_OPRA_PREFLIGHT_APPROVED")!="1"):
        return base
    from ameiva_integrity import ET,stamp,session_class
    at=at or datetime.now(timezone.utc)
    class NoRedirect(HTTPRedirectHandler):
        def redirect_request(self,*args,**kwargs):return None
    def fetch(url,headers):
        with build_opener(ProxyHandler({}),NoRedirect()).open(Request(url,headers=headers),timeout=12) as r:
            raw=r.read(500001)
            if len(raw)>500000:raise ValueError("oversized response")
            return json.loads(raw)
    transport=transport or fetch
    url="https://data.alpaca.markets/v1beta1/options/snapshots/SPY?"+urlencode({"feed":"opra","limit":5,"expiration_date_gte":at.astimezone(ET).date().isoformat()})
    headers={"APCA-API-KEY-ID":os.environ["APCA_API_KEY_ID"],"APCA-API-SECRET-KEY":os.environ["APCA_API_SECRET_KEY"]}
    try:
        data=transport(url,headers)
        received=at if transport is not fetch else datetime.now(timezone.utc)
        rows=[]
        for cid,sample in data.get("snapshots",{}).items():
            try:
                if not re.fullmatch(r"SPY\d{6}[CP]\d{8}",cid):continue
                q=sample["latestQuote"];exchange=stamp(q["t"])
                age=(received-exchange).total_seconds()
                bid,ask,bs,az=(q[k] for k in ("bp","ap","bs","as"))
                if not all(isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v) and v>0 for v in (bid,ask,bs,az)) or bid>=ask:continue
                rows.append({"contract_id":cid,"bid":bid,"ask":ask,"bid_size":bs,"ask_size":az,"exchange_at":exchange.isoformat(),"received_at":received.isoformat(),
                             "recent_reported":0<=age<=5 and session_class(received)=="REGULAR" and session_class(exchange)=="REGULAR",
                             "reported_age_seconds":age,"independently_authenticated":False})
            except (TypeError,KeyError,ValueError,OverflowError):continue
        return dict(base,status="RECENT_REPORTED_OPRA_SAMPLE" if any(r["recent_reported"] for r in rows) else "OPRA_REQUEST_SUCCEEDED_NO_FRESH_SAMPLE",
                    checked_at=received.isoformat(),explicit_opra_request_succeeded=True,rows=rows[:5],entitlement_verified=False)
    except HTTPError as exc:
        return dict(base,status="OPRA_AUTH_OR_ENTITLEMENT_DENIED" if exc.code in (401,403) else "OPRA_REQUEST_FAILED",http_status=exc.code,checked_at=at.isoformat())
    except Exception as exc:return dict(base,status="OPRA_REQUEST_FAILED",error=type(exc).__name__,checked_at=at.isoformat())
