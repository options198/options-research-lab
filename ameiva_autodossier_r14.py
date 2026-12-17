"""Build private descriptive dossiers from existing local captures without UI requests.
No fabricated consensus, model inputs, quote attestations or execution.
"""
import os,json,tempfile
from datetime import datetime,timezone
from pathlib import Path
from ameiva_integrity import stamp
from ameiva_shadow_r14 import digest

def collect(root):
    from noesis_workspace import local_market,local_contracts,filing_context,load_latest_decision_packet
    from noesis_market_context import read_context
    from ameiva_chart_feed import read
    from noesis_tape_context import summarize
    from ameiva_dossier import build as dossier
    from ameiva_desk_r12 import build
    root=Path(root);at=datetime.now(timezone.utc)
    market=local_market(root,at);contracts=local_contracts(root,at);history=read_context(root,at)
    charts=read(root,at)
    if charts is not None:history=dict(history,charts=charts)
    tape=summarize(market,history,contracts,at)
    packet=load_latest_decision_packet(root)
    research={"decision_packet":{"status":"CACHED_RESEARCH_ONLY","cached":True,"result":packet}} if packet else {}
    state=dict(asof=at.isoformat(),market=market,contracts=contracts,tape=tape,historical_context=history,
               market_session=market.get("current_session"),research=research,news=filing_context(root,at))
    state["dossier"]=dossier(state)
    desk=build(state,at)
    # Separate descriptive snapshot; never write to the canonical evidence input path.
    payload={"schema":"DESCRIPTIVE_DOSSIER_R14","asof":at.isoformat(),"symbols":desk["symbols"],
             "market_status":desk["market_status"],"blockers":desk["blockers"],"decision":"PASS",
             "execution_authorized":False,"canonical_bundle_created":False}
    root.mkdir(parents=True,exist_ok=True);tmp=None
    try:
        with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=root,delete=False) as f:
            tmp=Path(f.name);json.dump({"payload":payload,"sha256":digest(payload)},f,allow_nan=False)
        os.replace(tmp,root/"ameiva_descriptive_dossiers.json")
    finally:
        if tmp is not None:tmp.unlink(missing_ok=True)
    return {"status":"DESCRIPTIVE_ONLY","symbols":len(payload["symbols"]),"asof":payload["asof"],
            "canonical_bundle_created":False,"decision":"PASS"}

def read_status(root,at):
    try:
        p=Path(root)/"ameiva_descriptive_dossiers.json"
        if p.stat().st_size>20_000_000:raise ValueError("oversized")
        x=json.loads(p.read_text(encoding="utf-8"));v=x["payload"]
        if x["sha256"]!=digest(v) or v["schema"]!="DESCRIPTIVE_DOSSIER_R14" or v["decision"]!="PASS":raise ValueError("invalid snapshot")
        age=(stamp(at)-stamp(v["asof"])).total_seconds()
        if age<0:raise ValueError("future snapshot")
        return {"status":"DESCRIPTIVE_ONLY" if age<=90 else "STALE_DESCRIPTIVE_ONLY","asof":v["asof"],"age_seconds":age,
                "symbols":len(v["symbols"]),"canonical_bundle_created":False}
    except (OSError,ValueError,KeyError,TypeError):return {"status":"MISSING_OR_INVALID","canonical_bundle_created":False}
