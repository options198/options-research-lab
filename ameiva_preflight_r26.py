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
