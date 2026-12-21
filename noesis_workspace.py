"""Ameiva private Python research gateway. Localhost only; no trades or broker access."""
import csv
from noesis_tape_context import summarize
from ameiva_opportunities import build as build_opportunities
from ameiva_validation import report as validation_report, forecast_report, freeze_forecasts
from ameiva_stream_status import read as read_stream
from ameiva_flow import read as read_flow
from ameiva_chart_feed import read as read_chart_feed, worker as chart_worker
from ameiva_integrity import market_bar_integrity, current_session, option_quote_integrity
from ameiva_dossier import build as build_dossier
from ameiva_operational_status import build as operational_status
from noesis_market_context import read_context, worker
import importlib
import importlib.util
import json
import math
import os
from datetime import datetime, timezone, timedelta
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MODES = ("Opportunity Desk", "Assistant", "Pulse", "Flow", "Options", "Deep Research", "Foresight", "Research Journal", "Sentinel")
BRAND = "Astronaut Options Intelligence"
PRODUCT = "Astronaut Options Intelligence Terminal"
RELEASE = "0.5.1-founder-rc1"
ENGINE_CALLS = {
    "historical": ("event_forecast", "forecast_curve"),
    "catalyst_reasoning": ("noesis_reasoning", "reason"),
    "volatility": ("volatility_intelligence", "forecast_variance"),
    "contract_ev": ("empirical_contract", "research_rank"),
    "valuation": ("catalyst_integration", "research_run"),
}
MAX_AGE = 120
FORECAST_FREEZE_STATUS = {"active":False,"last_bundle":None,"last_case_id":None,"last_error":None}
def utc(s):
    t = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    if t.utcoffset() is None:
        raise ValueError("timezone required")
    return t.astimezone(timezone.utc)
def finite(x):
    v = float(x)
    if not math.isfinite(v):
        raise ValueError("nonfinite")
    return v
def json_safe(x):
    if isinstance(x, dict): return {str(k):json_safe(v) for k,v in x.items()}
    if isinstance(x, (list,tuple)): return [json_safe(v) for v in x]
    if isinstance(x, float) and not math.isfinite(x): return None
    return x
def age(at, stamp):
    return (at-utc(stamp)).total_seconds()
def csv_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))
def optional_number(value):
    try:return finite(value)
    except (TypeError,ValueError,OverflowError):return None

def _read_market(path, at):
    session = current_session(at)
    try:
        before=path.stat()
        rows = csv_rows(path)
        after=path.stat()
        if (before.st_size,before.st_mtime_ns)!=(after.st_size,after.st_mtime_ns):
            return {"status":"SCANNER_CHANGED_DURING_READ","rows":[],"quote_verified":False,
                    "current_session":session,"fresh_regular_count":0}
        out=[]
        rejected=0
        for r in rows:
            try:
                integrity = market_bar_integrity(r["Bar_Time_CT"], at, interval_seconds=60, max_age_seconds=MAX_AGE)
                fresh = integrity["fresh"]
                status = integrity["status"]
                out.append({
                    "ticker":r["Ticker"],"sector":r["Sector"],"price":finite(r["Price"]),
                    "change":finite(r["Change_%"]),"bar_at":r["Bar_Time_CT"],
                    "bar_end_at":integrity["bar_end_at"],"age_seconds":round(integrity["age_seconds"]),
                    "fresh":fresh,"session_class":integrity["bar_session"],
                    "current_session":integrity["current_session"],"freshness_status":status,
                    "session_open_at":integrity["session_open_at"],"session_close_at":integrity["session_close_at"],
                    "vwap_est":optional_number(r.get("VWAP_Est")),
                    "momentum_5m_pct":optional_number(r.get("5m_%")),
                    "momentum_15m_pct":optional_number(r.get("15m_%")),
                    "opening_high":optional_number(r.get("OR_High")),
                    "opening_low":optional_number(r.get("OR_Low")),
                    "gap_pct":optional_number(r.get("Gap_%")),
                    "intraday_pct":optional_number(r.get("Intraday_%")),
                    "signal":r.get("Signal") if fresh else "PASS_"+status,
                })
            except (KeyError,ValueError,TypeError,OverflowError):
                rejected+=1
                continue
        if any(x["fresh"] for x in out):
            status = "REGULAR_SESSION_RECENT_BARS_UNVERIFIED"
        elif any(x["session_class"] == "AFTER_HOURS" for x in out):
            status = "AFTER_HOURS_OBSERVATIONS_ONLY"
        elif session["state"] != "REGULAR":
            status = "SESSION_CLOSED_OR_NOT_OPEN"
        else:
            status = "STALE_OR_MISSING"
        return {"status":status,"rows":out,"source":"local scanner / reported minute bars",
                "quote_verified":False,"current_session":session,
                "fresh_regular_count":sum(bool(x["fresh"]) for x in out),
                "raw_row_count":len(rows),"rejected_row_count":rejected,
                "file_written_at":datetime.fromtimestamp(before.st_mtime,timezone.utc).isoformat()}
    except (OSError,csv.Error,UnicodeError):
        return {"status":"MISSING","rows":[],"quote_verified":False,"current_session":session,
                "fresh_regular_count":0}


def local_market(root,at):
    root=Path(root)
    external=root/"ameiva_latest_scan.csv"
    if not external.is_file():external=root/"noesis_latest_scan.csv"
    observed=_read_market(external,at)
    if observed.get("fresh_regular_count",0)>0:return dict(observed,scanner_path=external.name)
    managed=root/"ameiva_managed_scan.csv"
    if managed.is_file():
        candidate=_read_market(managed,at)
        if candidate.get("fresh_regular_count",0)>0 or not observed.get("rows"):
            return dict(candidate,scanner_path=managed.name)
    return dict(observed,scanner_path=external.name)

def _read_contract_report(selected,at):
    try:
        before=selected.stat()
        written=datetime.fromtimestamp(before.st_mtime,timezone.utc)
        report_age=(at-written).total_seconds()
        recent=0<=report_age<=MAX_AGE
        records=csv_rows(selected)
        after=selected.stat()
        if (before.st_size,before.st_mtime_ns)!=(after.st_size,after.st_mtime_ns):
            return {"status":"REPORT_CHANGED_DURING_READ","rows":[],"quote_status_counts":{},"quote_metadata_valid_count":0}
        out=[]
        counts={}
        for r in records:
            integrity=option_quote_integrity(r,at)
            status=integrity["status"]
            counts[status]=counts.get(status,0)+1
            bid=optional_number(r.get("bid"))
            ask=optional_number(r.get("ask"))
            strike=optional_number(r.get("strike"))
            side=r.get("side",r.get("right"))
            expiry=r.get("expiry",r.get("expiration",r.get("expires_at")))
            premium=100*ask if ask is not None and ask>0 else None
            breakeven=(strike+ask if side=="C" else strike-ask if side=="P" else None) if strike is not None and ask is not None else None
            out.append({
                "ticker":r.get("ticker",r.get("underlying")),
                "contract_id":r.get("contract_id",r.get("occ_symbol",r.get("option_symbol",r.get("id",r.get("contract"))))),
                "side":side,"expiry":expiry,"strike":strike,
                "bid":bid,"ask":ask,"premium":premium,"breakeven":breakeven,
                "spread_pct":integrity.get("spread_pct"),
                "bid_size":optional_number(r.get("bid_size",r.get("bs"))),
                "ask_size":optional_number(r.get("ask_size",r.get("as"))),
                "quote_at":r.get("quote_at",r.get("quote_time",r.get("exchange_at"))),
                "captured_at":r.get("captured_at",r.get("received_at")),
                "quote_source":integrity.get("source_id"),
                "quote_age_seconds":integrity.get("quote_age_seconds"),
                "quote_integrity":integrity,"status":status,
            })
        valid=sum(1 for x in out if recent and x["quote_integrity"]["metadata_valid"])
        return {
            "status":"UNVERIFIED_QUOTES" if recent else "STALE_OR_FUTURE_REPORT",
            "file":selected.name,"rows":out,"report_written_at":written.isoformat(),
            "report_age_seconds":round(report_age),"report_recent":recent,
            "quote_status_counts":counts,"quote_metadata_valid_count":valid,
            "quote_timestamp_verified":False,"independent_quote_authentication":False,
            "execution_authorized":False,
            "limitations":[
                "Report file age is not quote age; each row is assessed independently.",
                "Metadata consistency does not independently authenticate the data vendor.",
                "Only standard OCC identities, explicit source/provenance, quote timestamps, sizes and regular-session quotes can pass metadata checks.",
            ],
        }
    except (OSError,csv.Error):
        return {"status":"UNREADABLE","rows":[],"quote_status_counts":{},"quote_metadata_valid_count":0}
def local_contracts(root,at=None):
    """Latest report per explicitly named issuer, plus latest legacy report for others."""
    import re
    from collections import Counter
    root=Path(root);at=at or datetime.now(timezone.utc)
    empty={"status":"MISSING","rows":[],"quote_status_counts":{},"quote_metadata_valid_count":0}
    try:
        files=sorted(list(root.glob("ameiva_contracts_*.csv"))+list(root.glob("noesis_contracts_*.csv")),
                     key=lambda p:(p.stat().st_mtime_ns,p.name),reverse=True)
        if not files:return empty
        named={};legacy=None
        for p in files:
            m=re.fullmatch(r"ameiva_contracts_([A-Z][A-Z0-9.]{0,9})_\d{8}T\d{6}_\d{6}Z\.csv",p.name)
            if m:named.setdefault(m.group(1),p)
            elif legacy is None:legacy=p
        if not named:return _read_contract_report(legacy,at)
        if len(named)>64:return dict(empty,status="TOO_MANY_REPORT_ISSUERS")
        selected=[];rows=[];bad=[];claimed=set(named)
        for issuer,p in named.items():
            report=_read_contract_report(p,at)
            selected.append(dict(issuer=issuer,file=p.name,status=report["status"]))
            if any(r.get("ticker")!=issuer for r in report["rows"]):
                bad.append(issuer);continue
            rows.extend(dict(r,report_file=p.name,report_recent=report.get("report_recent",False)) for r in report["rows"])
        if legacy:
            report=_read_contract_report(legacy,at)
            selected.append(dict(issuer=None,file=legacy.name,status=report["status"]))
            rows.extend(dict(r,report_file=legacy.name,report_recent=report.get("report_recent",False)) for r in report["rows"] if r.get("ticker") not in claimed)
        duplicates=Counter(r["contract_id"] for r in rows if r.get("contract_id"))
        rows=[r for r in rows if not r.get("contract_id") or duplicates[r["contract_id"]]==1]
        counts=Counter(r["status"] for r in rows)
        return dict(empty,status="MULTI_ISSUER_OBSERVATIONS_UNVERIFIED",rows=rows,quote_status_counts=dict(counts),
                    quote_metadata_valid_count=sum(bool(r["report_recent"] and r["quote_integrity"]["metadata_valid"]) for r in rows),
                    reports=selected,issuer_mismatch_reports=bad,quote_timestamp_verified=False,
                    independent_quote_authentication=False,execution_authorized=False)
    except OSError:return dict(empty,status="UNREADABLE")

def invoke(name, *args, **kwargs):
    module,fn=ENGINE_CALLS[name]
    try:
        value=getattr(importlib.import_module(module),fn)(*args,**kwargs)
        return {"status":"RAN_RESEARCH_ONLY","result":value}
    except Exception as exc:
        return {"status":"BLOCKED","reason":type(exc).__name__+": "+str(exc)[:180]}
def evidence(bundle,at,root=None):
    """Run the bounded local research engines, then assemble one canonical packet."""
    result={name:{"status":"MISSING_EVIDENCE"} for name in ENGINE_CALLS}
    if not bundle:return result
    try:
        q=bundle["query"]
        decision_age=age(at,q["decision_at"])
        if not 0<=decision_age<=MAX_AGE:
            raise ValueError("research decision stale or future")
        from session_clock import EquitySessionClock
        clock=EquitySessionClock()
        if bundle.get("data_kind"):
            if decision_age<=5:
                result["catalyst_reasoning"]=invoke("catalyst_reasoning",bundle)
                reasoning=(result.get("catalyst_reasoning") or {}).get("result")
                if root is not None and bundle.get("data_kind")=="PROSPECTIVE_RESEARCH" and reasoning:
                    try:
                        case_id=freeze_forecasts(root,reasoning,bundle,datetime.now(timezone.utc))
                        result["forecast_freeze"]={"status":"FROZEN","case_id":case_id}
                    except (OSError,ValueError,KeyError,TypeError,OverflowError) as exc:
                        result["forecast_freeze"]={"status":"BLOCKED","reason":str(exc)[:180]}
            else:
                result["catalyst_reasoning"]={"status":"BLOCKED","reason":"decision older than 5 seconds"}
        rows=bundle.get("history")
        if rows is not None:
            result["historical"]=invoke("historical",rows,q,clock=clock)
        if "variance_panel" in bundle:
            result["volatility"]=invoke("volatility",bundle["variance_panel"],q["decision_at"],clock=clock)
        if rows is not None and "market" in bundle and "contracts" in bundle:
            if decision_age>5:
                result["contract_ev"]={"status":"BLOCKED","reason":"decision older than 5 seconds at report time"}
                result["contract_ev_by_horizon"]={str(h):dict(result["contract_ev"]) for h in (60,390,780)}
            else:
                contract_results={}
                for horizon in (60,390,780):
                    contract_results[str(horizon)]=invoke("contract_ev",rows,q,bundle["market"],bundle["contracts"],horizon,
                                                           clock=clock,pricing="american",max_age=5,max_skew=3)
                result["contract_ev_by_horizon"]=contract_results
                result["contract_ev"]=contract_results.get("60",{"status":"MISSING"})
        if all(k in bundle for k in ("valuation_event","valuation_market","scenarios","valuation_contracts")):
            if utc(bundle["valuation_market"]["decision_at"])!=utc(q["decision_at"]):
                raise ValueError("valuation decision mismatch")
            result["valuation"]=invoke("valuation",bundle["valuation_event"],bundle["valuation_market"],
                                         bundle["scenarios"],bundle["valuation_contracts"])
        reasoner=result.get("catalyst_reasoning",{})
        contract_results=result.get("contract_ev_by_horizon",{})
        ready_contracts={h:v for h,v in contract_results.items() if v.get("status")=="RAN_RESEARCH_ONLY"}
        if reasoner.get("status")=="RAN_RESEARCH_ONLY" and ready_contracts:
            try:
                from noesis_decision_packet import build,save_packet
                packet_report=dict(reasoner["result"])
                engines=dict(packet_report.get("engines",{}))
                engines["empirical_contract"]={h:{"result":v["result"]} for h,v in ready_contracts.items()}
                packet_report["engines"]=engines
                packet=build(packet_report,bundle)
                if root is not None:
                    save_packet(root,packet)
                result["decision_packet"]={"status":"RESEARCH_ONLY","result":packet}
            except (ValueError,KeyError,TypeError,OverflowError) as exc:
                result["decision_packet"]={"status":"BLOCKED","reason":str(exc)[:180]}
    except Exception as exc:
        result["bundle"]={"status":"BLOCKED","reason":type(exc).__name__+": "+str(exc)[:180]}
    return result

def filing_context(root,at):
    """SEC capture envelopes are local evidence, not certified dissemination times."""
    from hashlib import sha256
    out=[]
    for p in sorted(root.glob("noesis_sec_*.json"))[-50:]:
        try:
            from point_in_time_sources import digest, sec_events
            with p.open(encoding="utf-8") as f: saved=json.load(f)
            capture=saved["capture"]
            if digest(capture)!=saved["envelope_sha256"]:continue
            received=utc(capture["received_at"])
            if received>at:continue
            normalized=sec_events(capture,at)
            for item in normalized["records"]:
                if at-timedelta(days=7)<=utc(item["accepted_at"])<=received:
                    out.append(dict(item,captured_at=received.isoformat(),capture_age_seconds=round((at-received).total_seconds())))
        except (OSError,ValueError,KeyError,TypeError,ImportError):continue
    unique={ (x["cik"],x["accession"]):x for x in out }
    return {"status":"SEC_CONTEXT_ONLY" if unique else "MISSING_SEC_CAPTURE",
            "note":"Recent SEC filings only; no breaking-news or market-dissemination verification.",
            "records":sorted(unique.values(),key=lambda x:x["accepted_at"],reverse=True)[:100]}
def capture_sec_once(root,cik):
    from point_in_time_sources import capture_sec, save_capture
    root=Path(root)
    data=capture_sec(cik)
    stamp=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
    path=root/("noesis_sec_"+str(cik).zfill(10)+"_"+stamp+".json")
    save_capture(path,data)
    return path
def journal_summary(root):
    """Read content-addressed dossiers; never modify the legacy experiment ledger."""
    import hashlib
    folder=Path(root)/"noesis_decisions"
    count=0; invalid=0; records=[]
    try:
        files=sorted(folder.glob("*.json"), key=lambda p:p.stat().st_mtime, reverse=True)
        for p in files[:100]:
            try:
                if p.stat().st_size>20_000_000:raise ValueError("packet too large")
                raw=p.read_bytes()
                if hashlib.sha256(raw).hexdigest()!=p.stem:raise ValueError("digest mismatch")
                packet=json.loads(raw)
                if packet.get("decision")!="PASS" or packet.get("live_authorized") is not False:raise ValueError("unsupported packet")
                records.append({k:packet.get(k) for k in ("symbol","event_id","decision_at","data_kind","decision","version")})
                count+=1
            except (OSError,ValueError,TypeError):invalid+=1
        return {"status":"RESEARCH_RECORDS_ONLY","records":records,"checked":count+invalid,"valid":count,"invalid":invalid,
                "total_files":len(files),"outcomes_verified":False}
    except OSError:return {"status":"UNAVAILABLE","records":[],"outcomes_verified":False}

def load_latest_decision_packet(root):
    """Load the newest immutable canonical packet for display as cached research only."""
    import hashlib
    folder=Path(root)/"noesis_decisions"
    try:
        files=sorted(folder.glob("*.json"),key=lambda p:p.stat().st_mtime,reverse=True)
        for path in files[:100]:
            try:
                raw=path.read_bytes()
                if hashlib.sha256(raw).hexdigest()!=path.stem:continue
                packet=json.loads(raw)
                if packet.get("decision")=="PASS" and packet.get("live_authorized") is False:
                    return packet
            except (OSError,ValueError,TypeError):
                continue
    except OSError:
        return None
    return None


def evidence_paths(root):
    manifest=os.environ.get("AMEIVA_EVIDENCE_MANIFEST")
    if manifest:return [Path(manifest)]
    configured=os.environ.get("AMEIVA_EVIDENCE_BUNDLE")
    if configured:return [Path(configured)]
    inbox=Path(root)/"ameiva_evidence_inbox"
    if (inbox/"producer.json").exists() or (inbox/"current_manifest.json").exists():return [inbox/"current_manifest.json"]
    return [
        Path(root)/"ameiva_evidence_bundle.json",Path(root)/"noesis_evidence_bundle.json"]

def read_evidence_bundle(root):
    """Prefer the canonical file. Never silently fall back from an invalid existing file."""
    manifest=os.environ.get("AMEIVA_EVIDENCE_MANIFEST")
    if manifest:
        if os.environ.get("AMEIVA_EVIDENCE_BUNDLE"):
            return None,{"status":"CONFLICTING_EVIDENCE_INPUTS","file":None}
        try:
            from ameiva_evidence_assembly import assemble
            return assemble(manifest),{"status":"ASSEMBLED_UNVERIFIED","file":Path(manifest).name}
        except FileNotFoundError:
            return None,{"status":"MISSING_MANIFEST_OR_COMPONENT","file":Path(manifest).name}
        except (OSError,ValueError,TypeError,KeyError,AttributeError,OverflowError) as exc:
            return None,{"status":"ASSEMBLY_BLOCKED","file":Path(manifest).name,"reason":str(exc)[:180]}
    inbox=Path(root)/"ameiva_evidence_inbox"
    if not os.environ.get("AMEIVA_EVIDENCE_BUNDLE") and ((inbox/"producer.json").exists() or (inbox/"current_manifest.json").exists()):
        try:
            from ameiva_evidence_inbox_r21 import prepare
            from ameiva_evidence_assembly import assemble
            status=prepare(inbox)
            if status["status"] not in ("ASSEMBLED_UNVERIFIED","UNCHANGED_ASSEMBLED_UNVERIFIED"):
                return None,dict(status,file="producer.json")
            return assemble(inbox/"current_manifest.json"),dict(status,file="current_manifest.json")
        except (OSError,ValueError,TypeError,KeyError,AttributeError,OverflowError):
            return None,{"status":"PRODUCER_OR_COMPONENT_REJECTED","file":"producer.json"}
    for path in evidence_paths(root):
        try:
            before=path.stat()
        except FileNotFoundError:
            continue
        except OSError:
            return None,{"status":"UNREADABLE","file":path.name}
        try:
            if before.st_size>20_000_000:
                return None,{"status":"TOO_LARGE","file":path.name}
            with path.open(encoding="utf-8-sig") as handle:
                raw=handle.read(20_000_001)
            after=path.stat()
            if len(raw)>20_000_000:
                return None,{"status":"TOO_LARGE","file":path.name}
            if (before.st_size,before.st_mtime_ns)!=(after.st_size,after.st_mtime_ns):
                return None,{"status":"CHANGED_DURING_READ","file":path.name}
            from ameiva_evidence_assembly import unique_object,reject_constant,finite_float
            bundle=json.loads(raw,object_pairs_hook=unique_object,parse_constant=reject_constant,parse_float=finite_float)
            if not isinstance(bundle,dict) or not isinstance(bundle.get("query"),dict):
                return None,{"status":"INVALID_SCHEMA","file":path.name}
            return bundle,{"status":"PARSED_UNVERIFIED","file":path.name}
        except (OSError,ValueError,TypeError):
            return None,{"status":"INVALID_OR_UNREADABLE","file":path.name}
    return None,{"status":"MISSING","file":None}

def report(root, at=None):
    root=Path(root)
    at=at or datetime.now(timezone.utc)
    bundle,bundle_status=read_evidence_bundle(root)
    from ameiva_market_snapshot_r29 import canonicalize
    market=canonicalize(local_market(root,at),at)
    contracts=local_contracts(root,at)
    context=read_context(root,at)
    from astronaut_research_cache import context as cached_context
    context=cached_context(root,at,context)
    latest_charts=read_chart_feed(root,at)
    if latest_charts is not None:context=dict(context,charts=latest_charts)
    tape=summarize(market,context,contracts,at)
    research_state=evidence(bundle,at,root)
    packet_state=research_state.get("decision_packet") or {}
    if not packet_state.get("result"):
        cached_packet=load_latest_decision_packet(root)
        if cached_packet:
            research_state["decision_packet"]={"status":"CACHED_RESEARCH_ONLY","result":cached_packet,"cached":True}
    from ameiva_packet_freshness_r27 import classify
    packet_freshness=classify(research_state.get("decision_packet"),at)
    forecast_freeze=research_state.get("forecast_freeze")
    reasoning_result=(research_state.get("catalyst_reasoning") or {}).get("result")
    if not forecast_freeze and bundle and bundle.get("data_kind")=="PROSPECTIVE_RESEARCH" and reasoning_result:
        try:
            forecast_freeze={"status":"FROZEN","case_id":freeze_forecasts(root,reasoning_result,bundle,datetime.now(timezone.utc))}
        except (OSError,ValueError,KeyError,TypeError,OverflowError) as exc:
            forecast_freeze={"status":"BLOCKED","reason":str(exc)[:180]}
    opportunities=build_opportunities(market,tape,contracts,research_state,at)
    news=filing_context(root,at)
    stream=read_stream(root,at)
    flow=read_flow(root,at)
    validation=validation_report(root,at)
    forecast_validation=forecast_report(root,at)
    dossier_state={"asof":at.isoformat(),"market":market,"tape":tape,"contracts":contracts,
                   "research":research_state,"news":news,"historical_context":context,
                   "stream":stream,"flow":flow,"validation":validation,
                   "forecast_validation":forecast_validation}
    dossier=build_dossier(dossier_state)
    return json_safe({"tape":tape,"asof":at.isoformat(),"brand":BRAND,"product":PRODUCT,"release":RELEASE,"modes":MODES,
                      "python_backend":{"connected":True,"service":"ameiva-python-research","version":RELEASE},
                      "market":market,"market_session":market.get("current_session"),
                      "contracts":contracts,"opportunities":opportunities,"dossier":dossier,
                      "research":research_state,"news":news,"historical_context":context,
                      "journal":journal_summary(root),"flow":flow,"stream":stream,"validation":validation,
                      "forecast_validation":forecast_validation,"forecast_freeze":forecast_freeze,
                      "evidence_bundle_status":bundle_status,
                      "operational_status":operational_status(market,contracts,tape,research_state,forecast_validation,
                           bundle_present=bundle is not None,worker=FORECAST_FREEZE_STATUS),
                      "readiness":{"verified_live_quotes":False,"contract_quote_metadata_valid":contracts.get("quote_metadata_valid_count",0)>0,
                                   "regular_session_market_bars":market.get("fresh_regular_count",0)>0,
                                   "canonical_dossier":bool((research_state.get("decision_packet") or {}).get("result")),
                                   "canonical_dossier_current":packet_freshness["recent"],
                                   "deterministic_adversarial_review":True,"forecast_freeze_worker":dict(FORECAST_FREEZE_STATUS),
                                   "prospective_forecasts_frozen":forecast_validation.get("registered",0)>0,
                                   "independent_profitability":False,
                                   "client_access":False,"paid_billing":False},
                      "decision":"PASS","paper_fills_authorized":False,"live_authorized":False,
                      "scope":"Private research. Session-aware observations and quote metadata checks are not independent feed authentication or calibrated edge."})
def forecast_freeze_worker(root,stop,interval=1.0):
    """Track actual assembled content, not only manifest mtime; never rebase decisions."""
    from noesis_reasoning import fingerprint
    root=Path(root);last=None
    FORECAST_FREEZE_STATUS["active"]=True
    try:
        while not stop.wait(interval):
            try:
                bundle,source_status=read_evidence_bundle(root)
                if bundle is None:
                    FORECAST_FREEZE_STATUS["last_error"]=source_status["status"]
                    continue
                signature=fingerprint(bundle)
                if last==signature:continue
                if bundle.get("data_kind")!="PROSPECTIVE_RESEARCH":
                    last=signature;continue
                observed_at=datetime.now(timezone.utc)
                decision_at=bundle.get("query",{}).get("decision_at")
                if not decision_at or not 0<=age(observed_at,decision_at)<=5:
                    FORECAST_FREEZE_STATUS["last_error"]="Decision stale or future"
                    last=signature;continue
                result=evidence(bundle,observed_at,root)
                from ameiva_desk_r12 import current_alerts
                from ameiva_supervisor import persist_alerts
                publish_at=datetime.now(timezone.utc)
                persist_alerts(root,current_alerts({"research":result},publish_at),publish_at)
                try:
                    from astronaut_shadow_r45 import remember
                    FORECAST_FREEZE_STATUS["shadow"]=remember(root,bundle,result,datetime.now(timezone.utc))
                except Exception as exc:
                    FORECAST_FREEZE_STATUS["shadow"]="BLOCKED_"+type(exc).__name__
                freeze=result.get("forecast_freeze") or {}
                if freeze.get("status")=="FROZEN":
                    FORECAST_FREEZE_STATUS.update(last_case_id=freeze.get("case_id"),last_bundle=source_status.get("file"),last_error=None)
                elif freeze.get("status")=="BLOCKED":
                    FORECAST_FREEZE_STATUS["last_error"]=freeze.get("reason","forecast freeze blocked")
                else:
                    FORECAST_FREEZE_STATUS["last_error"]="No eligible forecast distribution returned"
                last=signature
            except (OSError,ValueError,KeyError,TypeError,OverflowError) as exc:
                FORECAST_FREEZE_STATUS["last_error"]=type(exc).__name__
    finally:
        FORECAST_FREEZE_STATUS["active"]=False


def serve(root,port=8766,collect_context=False):
    root=Path(root)
    from ameiva_source_worker import STATUS as SOURCE_STATUS, worker as source_worker
    from ameiva_build import DESK_REVISION
    page=Path(__file__).with_name("noesis_workspace.html").read_bytes()
    desk_page=Path(__file__).with_name("ameiva_desk_r12.html").read_bytes()
    from threading import Event, Thread, BoundedSemaphore
    from ameiva_supervisor import Supervisor,persist_alerts,alert_history,moomoo_cycle
    from ameiva_ticker_r24 import TickerService, packet_summary
    from ameiva_session_prep_r26 import build as session_prep
    ticker_service=TickerService(research_root=root)
    from ameiva_global_news_r25 import cycle as global_news_cycle,read as read_global_news
    from ameiva_session_prep_r25 import cycle as session_prep_cycle,read as read_session_prep
    from ameiva_global_tape_r25 import cycle as global_tape_cycle,read as read_global_tape
    from ameiva_quote_bridge_r25 import BridgeWorker
    quote_bridge=BridgeWorker(root)
    from ameiva_moomoo_research_r26 import ResearchBooks
    from ameiva_preflight_r26 import moomoo as moomoo_preflight,opra_config,opra_sample
    from ameiva_ollama_r26 import probe as ollama_probe,configured as local_enabled
    raw_books=ResearchBooks()
    from ameiva_scenario_r28 import ScenarioMonitor
    scenario_monitor=ScenarioMonitor(root,raw_books)
    stop=Event();supervisor=Supervisor(root,stop,stagger_seconds=0.75);stream_slots=BoundedSemaphore(4)
    from astronaut_gateway import Gateway
    gateway = Gateway()
    boot_status={"phase":"INITIALIZING_WORKERS"}
    def runtime_readiness(at):
        from ameiva_integrity import session_class
        from ameiva_readiness_r27 import summarize
        return summarize(supervisor.status(),raw_books.snapshot(at,session_class(at)=="REGULAR"),at,session_class(at),local_enabled(),os.environ.get("AMEIVA_MOOMOO_EXISTING_RIGHTS")=="1",DESK_REVISION)
    def data_readiness(at,market=None):
        from astronaut_data_readiness_r30 import build
        from ameiva_market_snapshot_r29 import canonicalize
        from ameiva_integrity import session_class
        market=market if market is not None else canonicalize(local_market(root,at),at)
        value=build(at,market,supervisor.status(),session_class(at),rights=os.environ.get("AMEIVA_MOOMOO_EXISTING_RIGHTS")=="1",local_model=local_enabled())
        from astronaut_research_cache import read as read_research
        cache=read_research(root,at)
        value["historical_stock_research"]={k:v for k,v in cache.items() if k!="rows"}
        for component in value["components"]:
            if component["name"]=="Realized volatility" and cache["current_completed_count"]>0:
                component.update(status="COMPLETED_DAILY_RESEARCH_OBSERVED",next_action="Adjusted completed-session calculations; independent exchange validation still required.",covered=cache["current_completed_count"])
        return value
    def extended_context(at):
        from astronaut_research_cache import read as read_research
        from astronaut_ticker_ai import review_state
        cached=read_research(root,at)
        ai=review_state(root,at,cached)
        from astronaut_quant_r38 import read_models,ledger
        from astronaut_free_feed import read as read_free_feed
        from astronaut_indicative import read as read_indicative
        jobs=supervisor.status()
        job=jobs.get("quote_bridge",{})
        from ameiva_integrity import session_class
        return {"research_cache":cached,"quant_models":read_models(root,at,cached),"quant_ledger":ledger(root,at),"ticker_briefs":ai["reviews"],"ticker_ai_coverage":{k:v for k,v in ai.items() if k!="reviews"},"free_broker_data":read_free_feed(root,at),"indicative_options":read_indicative(root,at),"indicative_worker":jobs.get("indicative_options",{}),"scenario_monitor":scenario_monitor.snapshot(at),"runtime_readiness":runtime_readiness(at),"moomoo_research":raw_books.snapshot(at,session_class(at)=="REGULAR"),
                "moomoo_preflight":jobs.get("moomoo_preflight",{}).get("result") or {"status":"WAITING_FOR_CHECK" if os.environ.get("AMEIVA_MOOMOO_EXISTING_RIGHTS")=="1" else "OPT_IN_REQUIRED"},
                "opra_preflight":jobs.get("opra_preflight",{}).get("result") or opra_config(),
                "local_model":jobs.get("local_model",{}).get("result") or {"status":"WAITING_FOR_CHECK" if local_enabled() else "DISABLED","inference_verified":False},
                "local_brief":jobs.get("local_brief",{}).get("result") or {"status":"WAITING_FOR_BRIEF" if local_enabled() else "DISABLED"},"global_news":read_global_news(root,at),"session_prep":read_session_prep(root,at),"global_tape":read_global_tape(root,at),
                "quote_bridge":{"job_state":job.get("state"),"last_success":job.get("last_success"),"result":job.get("result") or {"status":"WAITING_FOR_BRIDGE","decision":"PASS"}}}
    class Handler(BaseHTTPRequestHandler):
        def send_json(self,value,status=200):
            content=json.dumps(json_safe(value),allow_nan=False,default=str).encode()
            self.send_response(status)
            self.send_header("Content-Type","application/json")
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Content-Length",str(len(content)))
            self.end_headers()
            self.wfile.write(content)
        def do_POST(self):
            host=self.headers.get("Host","")
            if host not in ("127.0.0.1:"+str(port),"localhost:"+str(port)) or self.headers.get("Origin")!="http://"+host:
                self.send_error(403);return
            if self.path not in ("/api/ask","/api/forget"):self.send_error(404);return
            try:
                if self.headers.get_content_type()!="application/json":raise ValueError("JSON required")
                size=int(self.headers.get("Content-Length","0"))
                if not 0<size<=8192:raise ValueError("invalid request size")
                body=json.loads(self.rfile.read(size))
                if not isinstance(body,dict):raise ValueError("invalid request")
                from ameiva_agent import ask,forget
                if self.path=="/api/forget":
                    forget(root,body.get("session"))
                    self.send_json({"status":"deleted"})
                    return
                snapshot=report(root)
                snapshot.update(extended_context(datetime.now(timezone.utc)))
                if isinstance(body.get("ticker_frame"),str) and body.get("last_symbol"):
                    from ameiva_ticker_r24 import compact_research
                    selected=compact_research(ticker_service.research(body["last_symbol"],body["ticker_frame"]))
                    snapshot["on_demand_ticker"]=selected
                answer=ask(body.get("question"),snapshot,root,session=body.get("session"),last_symbol=body.get("last_symbol"),external=body.get("external_model") is True,remember_turn=body.get("remember") is True,local_model=body.get("local_model") is True)
                answer["market_snapshot_id"]=snapshot["market"]["snapshot_id"]
                answer["python_backend"]={"connected":True,"service":"ameiva-python-research","release":RELEASE}
                self.send_json(answer)
            except (ValueError,TypeError,KeyError) as exc:self.send_json({"error":str(exc)[:160]},400)
            except Exception:self.send_json({"error":"Research temporarily unavailable; no decision authorized."},503)
        def do_GET(self):
            if self.headers.get("Host","") not in ("127.0.0.1:"+str(port),"localhost:"+str(port)):
                self.send_error(403);return
            if self.path in ("/","/desk"):
                content,kind=desk_page,"text/html; charset=utf-8"
            elif self.path=="/classic":
                content,kind=page,"text/html; charset=utf-8"
            elif self.path.startswith("/api/ticker-research?"):
                try:
                    from urllib.parse import urlsplit,parse_qs
                    args=parse_qs(urlsplit(self.path).query,strict_parsing=True)
                    if set(args)!={"symbol","frame"} or any(len(v)!=1 for v in args.values()):raise ValueError("Invalid ticker query")
                    at=datetime.now(timezone.utc)
                    from ameiva_market_snapshot_r29 import canonicalize
                    obs=canonicalize(local_market(root,at),at)
                    result=ticker_service.research(args["symbol"][0],args["frame"][0],at)
                    from astronaut_indicative import read as read_indicative
                    result["indicative_options"]=read_indicative(root,at,args["symbol"][0])
                    result["market_snapshot_id"]=obs["snapshot_id"]
                    result["canonical_scanner_observation"]=next((r for r in obs["rows"] if r["ticker"]==args["symbol"][0]),None)
                    self.send_json(result)
                except (ValueError,TypeError):self.send_json({"error":"Invalid ticker or timeframe","decision":"PASS"},400)
                except Exception:self.send_json({"error":"Ticker research unavailable","decision":"PASS"},503)
                return
            elif self.path=="/api/scenario-research":
                self.send_json(scenario_monitor.snapshot(datetime.now(timezone.utc)))
                return
            elif self.path=="/api/pulse":
                self.send_json({"service":"ameiva-terminal","desk_revision":DESK_REVISION,"process_id":os.getpid(),"research_only":True,"execution_authorized":False,"worker_initialization":dict(boot_status),"workers_registered":len(supervisor.jobs),"opend":gateway.status(),"local_qwen_enabled":local_enabled()})
                return
            elif self.path=="/api/data-readiness":
                self.send_json(data_readiness(datetime.now(timezone.utc)))
                return
            elif self.path=="/api/readiness":
                self.send_json(runtime_readiness(datetime.now(timezone.utc)))
                return
            elif self.path=="/api/feed-check":
                from astronaut_feeds_r32 import report as feed_report
                from ameiva_integrity import session_class
                at=datetime.now(timezone.utc)
                audit=feed_report(root,at,lambda:raw_books.snapshot(at,session_class(at)=="REGULAR"),lambda:read_global_news(root,at))
                from astronaut_feeds_r34 import detail,headlines
                audit['options'].update(detail(raw_books.snapshot(at,session_class(at)=='REGULAR'),at))
                audit['option_history']=supervisor.status().get('option_history',{})
                audit["archive_audit_r39"]=supervisor.status().get("archive_audit_r39",{})
                audit['issuer_news']=supervisor.status().get('issuer_news',{})
                audit['headlines_last_hour']=headlines(read_global_news(root,at),at)
                audit['session']=session_class(at)
                audit['qwen']=supervisor.status().get('local_brief',{'state':'DISABLED'})
                audit['model_probe']=supervisor.status().get('local_model',{}).get('result',{})
                from astronaut_research_cache import read as read_research
                from astronaut_ticker_ai import review_state
                from astronaut_free_feed import read as read_free_feed
                cache=read_research(root,at)
                audit['free_research']={k:v for k,v in cache.items() if k!="rows"}
                ai=review_state(root,at,cache)
                audit['ticker_briefs']=ai['ever_reviewed']
                audit['ticker_ai_coverage']={k:v for k,v in ai.items() if k!='reviews'}
                from astronaut_quant_r38 import read_models,ledger
                models=read_models(root,at,cache)
                audit['quant_models']={k:v for k,v in models.items() if k!='rows'}
                from astronaut_recovery_r39 import summary
                from astronaut_research_cache import folder
                audit["recovery_r39"]=summary(folder(root))
                audit["shadow_r45"]=supervisor.status().get("shadow_r45",{})
                audit["event_ingest"]=FORECAST_FREEZE_STATUS.get("shadow","WAITING_FOR_PROSPECTIVE_EVENT")
                audit["stream_state"]=supervisor.status().get("option_stream",{}).get("state","NOT_ENABLED")
                audit['quant_ledger']=ledger(root,at)
                audit['quant_worker']=supervisor.status().get('quant_models_r38',{})
                feed=read_free_feed(root,at)
                audit['free_broker_data']={k:v for k,v in feed.items() if k not in ('stocks','options')}
                audit['ticker_worker']=supervisor.status().get('ticker_brief',{})
                from astronaut_indicative import read as read_indicative
                indic=read_indicative(root,at)
                audit['indicative_options']={k:v for k,v in indic.items() if k!="rows"}
                audit['indicative_worker']=supervisor.status().get("indicative_options",{})
                audit['history_worker']=supervisor.status().get('research_cache',{}).get('state')
                self.send_json(audit)
                return
            elif self.path=="/api/research-cache":
                from astronaut_research_cache import read as read_research
                from astronaut_ticker_ai import review_state
                from astronaut_free_feed import read as read_free_feed
                at=datetime.now(timezone.utc)
                cache=read_research(root,at)
                ai=review_state(root,at,cache)
                from astronaut_quant_r38 import read_models,ledger
                self.send_json(dict(cache,quant_models=read_models(root,at,cache),quant_ledger=ledger(root,at),ticker_briefs=ai["reviews"],ticker_ai_coverage={k:v for k,v in ai.items() if k!="reviews"},free_broker_data=read_free_feed(root,at)))
                return
            elif self.path.startswith("/api/indicative-options?"):
                from urllib.parse import urlsplit,parse_qs
                from astronaut_indicative import read as options_context,WATCH
                args=parse_qs(urlsplit(self.path).query)
                if set(args)!={"symbol"} or len(args["symbol"])!=1 or args["symbol"][0] not in WATCH:
                    self.send_json({"error":"Invalid symbol"},400);return
                self.send_json(options_context(root,datetime.now(timezone.utc),args["symbol"][0]));return
            elif self.path=="/api/moomoo-books":
                from ameiva_integrity import session_class
                at=datetime.now(timezone.utc)
                self.send_json(raw_books.snapshot(at,session_class(at)=="REGULAR"))
                return
            elif self.path=="/api/session-prep":
                self.send_json(extended_context(datetime.now(timezone.utc)))
                return
            elif self.path=="/api/desk":
                try:
                    from ameiva_desk_r12 import build as build_desk
                    snapshot=report(root)
                    at=utc(snapshot["asof"])
                    desk=build_desk(snapshot,at)
                    # One market snapshot; do not silently replace canonical prices with a second scanner read.
                    persist_alerts(root,desk["alerts"],at)
                    desk["alert_history"]=alert_history(root,at)
                    desk["canonical_packet"]=packet_summary(snapshot.get("research",{}).get("decision_packet",{}),at)
                    desk["calendar_session_prep"]=session_prep(at,snapshot.get("historical_context",{}),desk.get("catalyst_feed",[]))
                    desk["model_agent_configured"]=os.environ.get("AMEIVA_ENABLE_LLM")=="1" and bool(os.environ.get("OPENAI_API_KEY")) and bool(os.environ.get("AMEIVA_OPENAI_MODEL"))
                    desk["supervisor"]=supervisor.status()
                    desk.update(extended_context(at))
                    desk["data_readiness"]=data_readiness(at,snapshot["market"])
                    desk["evidence_ingestion"]=snapshot["evidence_bundle_status"]
                    desk["operational_status"]=snapshot["operational_status"]
                    from ameiva_shadow_r14 import score
                    desk["shadow_validation"]=score(root,at)
                    desk["stream"]=read_stream(root,at)
                    from ameiva_snapshot_adapter import identity
                    for q in desk["stream"].get("quotes",[]):
                        try:
                            sym,expiry,side,strike=identity(q["contract_id"])
                            if sym in desk["symbols"]:desk["symbols"][sym].setdefault("stream_observations",[]).append(dict(q,expiry=expiry,side=side,strike=strike))
                        except (ValueError,TypeError,KeyError):continue
                    from ameiva_autodossier_r14 import read_status
                    from ameiva_moomoo_observations_r14 import read as read_moomoo
                    desk["auto_dossiers"]=read_status(root,at)
                    desk["moomoo_raw"]=read_moomoo(root,at)
                    from ameiva_vendor_chain_r17 import read as read_vendor_chain
                    for sym,item in desk["symbols"].items():
                        item["vendor_chain"]=read_vendor_chain(root,sym,at)
                    self.send_json(desk)
                except Exception as exc:
                    print("Desk snapshot unavailable:",type(exc).__name__,flush=True)
                    self.send_json({"error":"Desk snapshot unavailable","decision":"PASS"},503)
                return
            elif self.path=="/api/alert-events":
                # Bounded, read-only SSE. Receipts are historical even if just recorded.
                if not stream_slots.acquire(blocking=False):
                    self.send_json({"error":"Too many local stream clients"},503);return
                try:
                    self.send_response(200)
                    self.send_header("Content-Type","text/event-stream; charset=utf-8")
                    self.send_header("Cache-Control","no-store")
                    self.send_header("X-Content-Type-Options","nosniff")
                    self.send_header("Connection","close")
                    self.end_headers()
                    self.connection.settimeout(3)
                    previous=None
                    for _ in range(25):
                        if stop.is_set():break
                        receipts=alert_history(root,datetime.now(timezone.utc))
                        token=tuple(r["journal_id"] for r in receipts)
                        if token!=previous:
                            payload=json.dumps(json_safe({"rows":receipts,"decision":"PASS","execution_authorized":False}),allow_nan=False)
                            self.wfile.write(("event: receipts\ndata: "+payload+"\n\n").encode())
                            previous=token
                        else:self.wfile.write(b": heartbeat\n\n")
                        self.wfile.flush()
                        if stop.wait(1):break
                except (OSError,ValueError):pass
                finally:
                    self.close_connection=True;stream_slots.release()
                return
            elif self.path=="/api/alert-review" or self.path.startswith("/api/alert-review?"):
                try:
                    from urllib.parse import urlsplit,parse_qs
                    from ameiva_alert_history_r22 import final_two_hours
                    args=parse_qs(urlsplit(self.path).query,strict_parsing=True)
                    if set(args)-{"date","offset"} or any(len(v)!=1 for v in args.values()):raise ValueError("invalid query")
                    result=final_two_hours(root,datetime.now(timezone.utc),args.get("date",[None])[0],
                                           offset=int(args.get("offset",["0"])[0]))
                    self.send_json(result)
                except (ValueError,TypeError,OverflowError):self.send_json({"error":"Invalid or unfinished session date; no decision authorized.","decision":"PASS"},400)
                return
            elif self.path=="/api/alert-history":
                self.send_json({"rows":alert_history(root,datetime.now(timezone.utc)),"decision":"PASS","execution_authorized":False})
                return
            elif self.path=="/healthz":
                import sys,importlib.util
                required=("astronaut_quant_r38","astronaut_ticker_ai","astronaut_free_feed","astronaut_research_cache","astronaut_indicative","astronaut_data_readiness_r30","astronaut_treasury_r30","ameiva_market_snapshot_r29","ameiva_session_prep_r26","ameiva_packet_freshness_r27","ameiva_scenario_r28","ameiva_live_capture_r27","ameiva_readiness_r27","ameiva_ollama_r26","ameiva_moomoo_research_r26","ameiva_preflight_r26","ameiva_global_tape_r25","ameiva_overnight_r25","ameiva_global_news_r25","ameiva_session_prep_r25","ameiva_quote_bridge_r25","ameiva_ticker_r24","ameiva_build","ameiva_feed_audit_r23","ameiva_moomoo_discovery_r23","ameiva_alert_history_r22","ameiva_history_audit_r21","ameiva_evidence_inbox_r21","ameiva_contract_discovery_r21","ameiva_supervisor","ameiva_managed_scanner","ameiva_shadow_r14","ameiva_option_stream_r14","ameiva_autodossier_r14","ameiva_moomoo_observations_r14","ameiva_desk_r12","ameiva_agent","ameiva_assistant","ameiva_opportunities","ameiva_flow","ameiva_stream_status","ameiva_validation","ameiva_integrity","ameiva_dossier","ameiva_adversarial","noesis_reasoning","noesis_decision_packet","noesis_chart_intelligence","session_clock","empirical_contract","volatility_intelligence","catalyst_integration")
                modules={}
                for name in required:
                    try:importlib.import_module(name);modules[name]="loaded"
                    except Exception as exc:modules[name]="unavailable:"+type(exc).__name__
                inputs={"scanner":any((root/name).is_file() for name in ("ameiva_latest_scan.csv","noesis_latest_scan.csv","ameiva_managed_scan.csv")),
                        "contracts":bool(list(root.glob("ameiva_contracts_*.csv"))+list(root.glob("noesis_contracts_*.csv"))),
                        "evidence_bundle":any(p.is_file() for p in evidence_paths(root))}
                content=json.dumps({"service":"ameiva-terminal","brand":BRAND,"product":PRODUCT,"release":RELEASE,"status":"ok","python_backend":"connected","python_version":sys.version.split()[0],"modules":modules,"modules_ready":all(v=="loaded" for v in modules.values()),"inputs":inputs,"model_agent_configured":os.environ.get("AMEIVA_ENABLE_LLM")=="1" and bool(os.environ.get("OPENAI_API_KEY")) and bool(os.environ.get("AMEIVA_OPENAI_MODEL")),"research_only":True,"session_state":current_session(datetime.now(timezone.utc))["state"],"forecast_freeze_worker":dict(FORECAST_FREEZE_STATUS),"source_collection":dict(SOURCE_STATUS),"supervisor":supervisor.status(),"desk_revision":DESK_REVISION,"local_model_configured":local_enabled(),"moomoo_research_configured":os.environ.get("AMEIVA_MOOMOO_EXISTING_RIGHTS")=="1","runtime_readiness":runtime_readiness(datetime.now(timezone.utc)),"model_connectivity_verified":False}).encode()
                kind="application/json"
            elif self.path=="/api/state":
                try:
                    content=json.dumps(report(root),allow_nan=False,default=str).encode()
                    kind="application/json"
                except Exception as exc:
                    print("Ameiva state unavailable:",type(exc).__name__,flush=True)
                    self.send_json({"error":"Research snapshot unavailable; no decision authorized.","decision":"PASS"},503)
                    return
            else:
                self.send_error(404);return
            self.send_response(200);self.send_header("Content-Type",kind)
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("X-Frame-Options","DENY")
            self.send_header("Referrer-Policy","no-referrer")
            self.send_header("Content-Length",str(len(content)));self.end_headers();self.wfile.write(content)
    print("AMEIVA INTELLIGENCE — Python research backend — http://127.0.0.1:"+str(port),flush=True)
    class DeskServer(ThreadingHTTPServer):
        # Keep room for health checks during a dashboard request burst.
        request_queue_size = 64
    server=DeskServer(("127.0.0.1",port),Handler)
    def initialize_workers():
        try:
            Thread(target=forecast_freeze_worker,args=(root,stop),daemon=True,name="forecast-freeze").start()
            from ameiva_feed_audit_r23 import cycle as feed_audit
            if collect_context:
                from astronaut_shadow_r45 import run as shadow_cycle
                supervisor.start("shadow_r45",lambda:shadow_cycle(root),60,max_backoff=300)
                from astronaut_feeds_r34 import audit_segments
                supervisor.start("archive_audit_r39",lambda:audit_segments(root),60,max_backoff=900)
                from astronaut_research_cache import cycle as research_cycle
                supervisor.start("research_cache",lambda:research_cycle(root,batch=3),15,max_backoff=900)
                from astronaut_quant_r38 import cycle as quant_cycle
                supervisor.start("quant_models_r38",lambda:quant_cycle(root,batch=2),3,max_backoff=300)
            supervisor.start("quote_bridge",quote_bridge.cycle,2,max_backoff=60)
            # Private public-feed reader; explicit disable available. Continues even when the equity session is closed.
            if os.environ.get("AMEIVA_DISABLE_GLOBAL_NEWS")!="1":
                from astronaut_feeds_r34 import issuer_news
                supervisor.start("issuer_news",lambda:issuer_news(root),90,max_backoff=900)
                supervisor.start("global_news",lambda:global_news_cycle(root),180,max_backoff=900)
            if collect_context or os.environ.get("AMEIVA_MOOMOO_EXISTING_RIGHTS")=="1":
                supervisor.start("global_tape",lambda:global_tape_cycle(root),300,max_backoff=1800)
                supervisor.start("session_prep",lambda:session_prep_cycle(root,ticker_service),300,max_backoff=1800)
            supervisor.start("feed_audit",lambda:feed_audit(root,provider_status=supervisor.status()),60,max_backoff=300)
            if collect_context and os.environ.get("ASTRONAUT_DISABLE_TREASURY")!="1":
                from astronaut_treasury_r30 import cycle as treasury_cycle
                supervisor.start("treasury_daily",lambda:treasury_cycle(root),900,max_backoff=3600)
            if collect_context:
                from ameiva_autodossier_r14 import collect as collect_dossiers
                supervisor.start("dossiers",lambda:collect_dossiers(root),30)
                from ameiva_chart_feed import collect as collect_charts
                from ameiva_managed_scanner import collect as collect_scan
                supervisor.start("market",lambda:collect_scan(root),60)
                from ameiva_history_audit_r21 import cycle as audit_history
                supervisor.start("history_audit",lambda:audit_history(root),900,max_backoff=3600)
                from itertools import cycle as repeat_pairs
                from ameiva_vendor_chain_r17 import collect as collect_vendor_chain,SYMBOLS
                pairs=repeat_pairs(tuple(SYMBOLS[i:i+2] for i in range(0,len(SYMBOLS),2)))
                def vendor_cycle():
                    at=datetime.now(timezone.utc)
                    symbols=next(pairs)
                    spots={r["ticker"]:r["price"] for r in local_market(root,at)["rows"] if r.get("fresh") is True and r.get("session_class")=="REGULAR"}
                    return collect_vendor_chain(root,symbols,spots)
                supervisor.start("vendor_chain",vendor_cycle,300,max_backoff=1800)
                from astronaut_indicative import cycle as indicative_cycle,WATCH as INDICATIVE_WATCH
                indicative_symbols=repeat_pairs(INDICATIVE_WATCH)
                # Explicitly indicative only, zero requests if credentials do not exist.
                supervisor.start("indicative_options",lambda:indicative_cycle(root,next(indicative_symbols)),300,max_backoff=1800)
                supervisor.start("charts",lambda:{"symbols":len(collect_charts(root)["charts"])},300,max_backoff=1800)
            if os.environ.get("AMEIVA_MOOMOO_EXISTING_RIGHTS")=="1":
                supervisor.start("opend_session",gateway.poll,5,max_backoff=60)
                supervisor.start("moomoo_preflight",gateway.guard(moomoo_preflight),300,max_backoff=900)
                from astronaut_free_feed import cycle as free_feed_cycle
                supervisor.start("free_broker_data",gateway.guard(lambda:free_feed_cycle(root)),20,max_backoff=300)
                from ameiva_live_capture_r27 import cycle as live_capture_cycle
                from astronaut_feeds_r34 import archive
                supervisor.start("option_history",lambda:archive(root),120,max_backoff=900)
                supervisor.start("moomoo_raw",gateway.guard(lambda:live_capture_cycle(root,raw_books,stop)),10,max_backoff=300)
                supervisor.start("scenario_monitor",scenario_monitor.cycle,10,max_backoff=120)
            if local_enabled():
                from ameiva_ollama_r26 import status as ollama_status
                supervisor.start("local_model",ollama_status,60,max_backoff=300)
                brief_cache={}
                def local_brief():
                    from astronaut_brief_r33 import evidence,run
                    from astronaut_feeds_r32 import report as check
                    from ameiva_integrity import session_class
                    from ameiva_market_snapshot_r29 import canonicalize
                    at=datetime.now(timezone.utc)
                    session=session_class(at)
                    if brief_cache.get('session')==session and (at-datetime.fromisoformat(brief_cache['asof'])).total_seconds()<(300 if session=='REGULAR' else 900):return dict(brief_cache)
                    from astronaut_research_cache import read as read_research,model_inputs
                    from astronaut_ticker_ai import review_state
                    coverage=review_state(root,at)
                    if coverage["model_integrated_reviewed"]<coverage["expected"]:
                        return {"status":"WAITING_FOR_INITIAL_TICKER_REVIEWS","completed":coverage["model_integrated_reviewed"],"expected":coverage["expected"],"market_inference":False,"execution_authorized":False,"decision":"PASS"}
                    books=raw_books.snapshot(at,session=='REGULAR')
                    news=read_global_news(root,at)
                    feeds=check(root,at,lambda:books,lambda:news)
                    market=canonicalize(local_market(root,at),at)
                    data=evidence(root,at,session,market,books,news,feeds)
                    cache=read_research(root,at)
                    # Use actual archived completed stock data even when the market is closed
                    # or there are no option quotes; bounded input avoids model overload.
                    for row in cache["rows"][:5]:
                        if row.get("status")=="COMPLETED_SESSION_CONTEXT":
                            inputs=model_inputs(cache,market,news,row["symbol"])
                            if "daily_"+row["symbol"] in inputs:
                                data["daily_"+row["symbol"]]=inputs["daily_"+row["symbol"]]
                    result=run(data,session,at)
                    if result['market_inference']:
                        brief_cache.clear()
                        brief_cache.update(result)
                    return result
                supervisor.start("local_brief",local_brief,300,max_backoff=900)
                def ticker_brief():
                    from astronaut_ticker_ai import cycle as model_cycle
                    from ameiva_market_snapshot_r29 import canonicalize
                    from ameiva_integrity import session_class
                    at=datetime.now(timezone.utc)
                    return model_cycle(root,canonicalize(local_market(root,at),at),read_global_news(root,at),session_class(at),at,require_quant=True)
                supervisor.start("ticker_brief",ticker_brief,2,max_backoff=300)
            if os.environ.get("AMEIVA_OPRA_PREFLIGHT_APPROVED")=="1":
                supervisor.start("opra_preflight",opra_sample,300,max_backoff=900)
            if os.environ.get("AMEIVA_ENABLE_OPTION_STREAM")=="1":
                from ameiva_option_stream_r14 import run as run_option_stream
                supervisor.start("option_stream",lambda:run_option_stream(root,stop),5,max_backoff=300)
            if os.environ.get("AMEIVA_ENABLE_SOURCE_COLLECTION")=="1":
                from ameiva_source_worker import cycle as source_cycle
                supervisor.start("sources",lambda:source_cycle(root),300,max_backoff=1800)
            boot_status.update(phase="WORKERS_REGISTERED")
        except Exception as exc:
            import traceback
            boot_status.update(phase="WORKER_INITIALIZATION_FAILED",error=type(exc).__name__)
            traceback.print_exc()
    # Network collectors and model initialization cannot delay the listening socket.
    Thread(target=initialize_workers,daemon=True,name="astronaut-init").start()
    try:server.serve_forever()
    finally:stop.set();server.server_close()
if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser()
    p.add_argument("--root",default=os.environ.get("USERPROFILE",str(Path.home())))
    p.add_argument("--port",type=int,default=8766)
    p.add_argument("--report",action="store_true")
    p.add_argument("--collect-context",action="store_true",help="Opt-in Yahoo private context collector")
    p.add_argument("--capture-sec",metavar="CIK",help="One official SEC capture; requires SEC_USER_AGENT")
    a=p.parse_args()
    if a.capture_sec:print(capture_sec_once(a.root,a.capture_sec))
    elif a.report:print(json.dumps(report(a.root),indent=2,allow_nan=False,default=str))
    else:serve(a.root,a.port,a.collect_context)
