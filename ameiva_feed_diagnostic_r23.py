"""Read-only Windows diagnostic for R22/R23. No purchases, secrets, orders or subscription changes."""
import datetime as dt
import importlib.util
import json
import os
import pathlib
import socket
import urllib.request
import urllib.error
import sys

PORTS=range(8766,8791)
CLIENT=urllib.request.build_opener(urllib.request.ProxyHandler({}))
def get(port,path,timeout=1):
    with CLIENT.open(f"http://127.0.0.1:{port}{path}",timeout=timeout) as response:
        data=response.read(16_000_001)
        if len(data)>16_000_000:raise ValueError("response too large")
        return json.loads(data)

def available(port):
    try:
        with socket.create_connection(("127.0.0.1",port),timeout=.5):return True
    except OSError:return False

def keys_present(environ):
    return {k:bool(environ.get(k)) for k in ("APCA_API_KEY_ID","APCA_API_SECRET_KEY","OPENAI_API_KEY","AMEIVA_OPENAI_MODEL")}

def summarize(health,state):
    op=state.get("operational_status") or {};stream=state.get("stream") or {};supervisor=health.get("supervisor") or {}
    worker={}
    for name in ("market","dossiers","charts","moomoo_raw","option_stream","vendor_chain","feed_audit"):
        v=supervisor.get(name)
        if not isinstance(v,dict):continue
        result=v.get("result") or {}
        worker[name]=dict(state=v.get("state"),failures=v.get("failures"),error=v.get("error"),
                         last_success=v.get("last_success"),result_status=result.get("status") if isinstance(result,dict) else None,
                         callback_counts=result.get("callbacks") if isinstance(result,dict) else None)
    sources=(health.get("source_collection") or {}).get("sources") or {}
    statuses={k:{field:v.get(field) for field in ("status","rows","error_type","http_status")} for k,v in sources.items() if isinstance(v,dict)}
    return dict(revision=health.get("desk_revision"),python_backend=health.get("python_backend"),modules_ready=health.get("modules_ready"),
        session=health.get("session_state"),inputs=health.get("inputs"),model_configured=health.get("model_agent_configured"),
        model_connectivity_verified=health.get("model_connectivity_verified"),source_active=(health.get("source_collection") or {}).get("active"),
        source_status=statuses,workers=worker,scanner=op.get("scanner"),options=op.get("options"),evidence=op.get("evidence"),validation=op.get("validation"),
        stream_status=stream.get("status"),stream_feeds=stream.get("feeds"),stream_quote_count=len(stream.get("quotes",[])),
        recent_reported_opra=sum(q.get("status")=="RECENT_REPORTED_OPRA_UNVERIFIED" for q in stream.get("quotes",[])),
        trade_authorized=False)

def main():
    print("Finding Ameiva on local ports. This may take up to 30 seconds.",flush=True)
    services=[]
    for port in PORTS:
        try:
            h=get(port,"/healthz",1.5)
            if h.get("service")!="ameiva-terminal":continue
            try:s=get(port,"/api/state",30);error=None
            except (OSError,ValueError,urllib.error.URLError) as e:s={};error=type(e).__name__
            services.append(dict(port=port,state_error=error,**summarize(h,s)))
        except (OSError,ValueError,AttributeError,urllib.error.URLError):continue
    # Only standard Moomoo OpenD's default local port and known Python environments.
    local=pathlib.Path(os.environ.get("LOCALAPPDATA",str(pathlib.Path.home()/".ameiva")))
    envs=list((local/"Ameiva"/"environments").glob("py*"))[:40]
    sdk_available=any((p/"Lib"/"site-packages"/"moomoo"/"__init__.py").is_file() or
        (p/"lib"/"python3.13"/"site-packages"/"moomoo"/"__init__.py").is_file() for p in envs)
    report=dict(schema="AMEIVA_FEED_DIAGNOSTIC_R23",asof=dt.datetime.now(dt.timezone.utc).isoformat(),services=services,
        moomoo=dict(default_opend_port=11111,local_tcp_listener=available(11111),
                    global_python_sdk=importlib.util.find_spec("moomoo") is not None,
                    ameiva_environment_sdk=sdk_available,quote_entitlement_verified=False),
        credentials_present_in_diagnostic_shell=keys_present(os.environ),
        notes=["Credential presence only; no credential values read into the report.","A local TCP listener is not proof of OpenD login or options entitlement.", 
               "The diagnostic shell and already-running service may have different environment variables.",
               "No external provider requests or account changes; after-hours cannot prove regular-session quote freshness."])
    downloads=pathlib.Path.home()/"Downloads";folder=downloads if downloads.is_dir() else pathlib.Path.home()
    out=folder/"Ameiva_Data_Status.json"
    out.write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(json.dumps(report,indent=2));print("\nREPORT:",out)
    if os.name=="nt":os.startfile(str(out))
    return report

if __name__=="__main__":main()
