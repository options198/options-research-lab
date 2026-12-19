"""Describe readiness using current evidence; never grant execution or promotion."""
from datetime import datetime,timezone,date
from zoneinfo import ZoneInfo
from ameiva_market_snapshot_r29 import CORE

def age(at,t):
    try:
        d=datetime.fromisoformat(str(t).replace("Z","+00:00"))
        if d.utcoffset() is None:return None
        a=(at-d).total_seconds()
        return a if a>=0 else None
    except (TypeError,ValueError,OverflowError):return None

def build(at,market,jobs,session,*,rights=False,local_model=False):
    if at.utcoffset() is None:raise ValueError("timezone required")
    def worker(name,max_age):
        j=jobs.get(name,{})
        a=age(at,j.get("last_success"))
        valid=a is not None and a<=max_age and j.get("state") not in ("BACKOFF","STOPPED")
        return j.get("result",{}) if valid and isinstance(j.get("result"),dict) else {}
    def row(name,status,action,**details):
        return {"name":name,"status":status,"next_action":action,**details}
    core=market.get("coverage",{}).get("core_recent",[])
    breadth=market.get("synchronized_breadth",{})
    treasury=worker("treasury_daily",3600)
    observed=False
    try:
        days=(at.astimezone(ZoneInfo("America/New_York")).date()-date.fromisoformat(treasury["latest"]["effective_date"])).days
        observed=(treasury.get("status")=="OFFICIAL_DAILY_OBSERVED" and treasury.get("intraday") is False
                  and age(at,treasury.get("received_at")) is not None and 0<=days<=7)
    except (KeyError,TypeError,ValueError):pass
    sources=worker("sources",900)
    rows=[
        row("Live stock prices","RECENT_BARS_UNVERIFIED" if core else "WAITING_FOR_REGULAR_BARS",
            "Verify quote rights and provider event times in the running OpenD session.",recent_core=core,expected_core=list(CORE)),
        row("Closing-session prices","SESSION_AWARE_CAPTURE_ONLY","Compare completed regular-session provider closes against an authorized close source."),
        row("VWAP","PROVIDER_OR_APPROXIMATION_NOT_VERIFIED","Verify session-only trade coverage or keep bar VWAP explicitly approximate."),
        row("Market breadth","COVERED_UNIVERSE_OBSERVED" if breadth.get("observed",0)>0 else "WAITING_FOR_SYNCHRONIZED_BARS",
            "Check synchronized coverage; never treat this subset as exchange-wide breadth.",observed=breadth.get("observed",0),bar_end_at=breadth.get("bar_end_at")),
        row("Treasury yields","OFFICIAL_DAILY_OBSERVED" if observed else "DAILY_FEED_PENDING_OR_STALE",
            "Daily curve only; intraday yields require separate authorized source."),
        row("Realized volatility","CALCULATION_AVAILABLE_DATA_VALIDATION_PENDING","Validate continuous, adjusted, completed-session historical bars."),
        row("Options bid/ask","ENTITLEMENT_AND_EXCHANGE_TIME_UNVERIFIED" if rights else "EXISTING_RIGHTS_OPT_IN_REQUIRED",
            "Observe real account rights, fresh bid/ask timestamps and quote sizes; no paid activation."),
        row("IV and Greeks","MODEL_AND_VENDOR_RECONCILIATION_PENDING","Require current option inputs, rates, expiry, dividends and independently checked valuation."),
        row("Catalyst calendar","SEC_COLLECTION_OBSERVED_UNVERIFIED" if any(isinstance(v,dict) and v.get("status")=="CAPTURED_UNVERIFIED" for v in sources.values()) else "OFFICIAL_CALENDAR_COVERAGE_PENDING",
            "Configure identified SEC client; verify official macro and issuer calendar coverage."),
        row("Portfolio exposure","READ_ONLY_ACCOUNT_SYNC_NOT_CONFIGURED","Explicit account/environment match required; never infer holdings."),
        row("Predictive intelligence","FORWARD_VALIDATION_PENDING","Freeze observations and evaluate actual outcomes after costs, independently.")
    ]
    return {"schema":"ASTRONAUT_DATA_READINESS_R30","asof":at.astimezone(timezone.utc).isoformat(),
            "session":session,"research_only":True,"execution_authorized":False,"decision":"PASS",
            "overall":"PARTIAL","snapshot_id":market.get("snapshot_id"),"components":rows,
            "treasury_daily":treasury if observed else {"status":"DAILY_FEED_PENDING_OR_STALE","intraday":False},
            "configuration":{"moomoo_existing_rights_opt_in":rights,"local_model_configured":local_model},
            "worker_states":{k:{"state":v.get("state"),"last_success":v.get("last_success"),"failures":v.get("failures"),"error":v.get("error")} for k,v in jobs.items()}}
