"""Compact runtime diagnostics; no network or secret values."""
from datetime import datetime,timezone

def age(at,value):
    try:
        t=datetime.fromisoformat(str(value).replace("Z","+00:00"))
        d=(at-t).total_seconds()
        return round(d,1) if d>=0 else None
    except (ValueError,TypeError):return None

def summarize(jobs,books,at,session,local_enabled,rights_enabled,revision):
    def job(name):
        j=jobs.get(name,{})
        d=j.get("result") or {}
        return {"worker_state":j.get("state","NOT_STARTED"),"status":d.get("status") or j.get("error") or "WAITING",
                "last_success":j.get("last_success"),"age_seconds":age(at,j.get("last_success")),"error":j.get("error") or d.get("error"),"result":d}
    a=job("local_model");f=job("feed_audit");b=job("local_brief");m=job("moomoo_raw");news=job("global_news");bridge=job("quote_bridge")
    scenario=job("scenario_monitor")
    recent=sum(r.get("recent_receipt") is True for r in books.get("rows",[]))
    audit_fresh=f["age_seconds"] is not None and f["age_seconds"]<=120
    local_fresh=a["age_seconds"] is not None and a["age_seconds"]<=180
    return {"revision":revision,"asof":at.isoformat(),"market_session":session,
        "stock_scanner":{"status":f["result"].get("stock_status") if audit_fresh else "AUDIT_PENDING_OR_STALE","fresh_regular_count":f["result"].get("fresh_regular") if audit_fresh else None,"audit_age_seconds":f["age_seconds"]},
        "moomoo":{"configured":rights_enabled,"status":books.get("status") if books.get("active") else m["status"],"worker_state":m["worker_state"],"book_count":len(books.get("rows",[])),"recent_push_receipts":recent,
                   "requested":books.get("requested",0),"accepted":books.get("accepted",0),"rejected":books.get("rejected",0),"discovery":books.get("discovery"),"exchange_quote_verified":False,"error":m["error"]},
        "local_ai":{"configured":local_enabled,"status":a["status"] if local_fresh or not local_enabled else "WAITING_OR_STALE_CHECK","model":a["result"].get("model"),"inference_verified":bool(local_fresh and a["result"].get("inference_verified")),"error":a["error"],"last_inference_at":a["result"].get("last_inference_at"),"brief_status":b["status"]},
        "global_news":{"status":news["status"],"last_success":news["last_success"],"age_seconds":news["age_seconds"]},
        "scenario_research":{"status":scenario["status"],"last_success":scenario["last_success"],"verified_ev":False},
        "canonical_options":{"status":bridge["status"],"independent_price_authentication":False,"forecast_profitability_verified":False},
        "decision":"PASS","execution_authorized":False}
