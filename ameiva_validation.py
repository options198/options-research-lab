"""Prospective research ledger: freeze hypotheses before exits; no executed or verified P&L claims."""
import hashlib,json,math
from pathlib import Path
from datetime import datetime,timezone
from statistics import mean

def stamp(x):
    t=datetime.fromisoformat(str(x).replace("Z","+00:00"))
    if t.utcoffset() is None:raise ValueError("aware timestamp required")
    return t.astimezone(timezone.utc)
def number(x):
    if isinstance(x,bool) or not isinstance(x,(int,float)) or not math.isfinite(x):raise ValueError("invalid number")
    return float(x)
def raw(value):return json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def immutable(folder,value):
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    content=raw(value);key=hashlib.sha256(content).hexdigest();path=folder/(key+".json")
    try:
        with path.open("xb") as f:f.write(content)
    except FileExistsError:
        if path.read_bytes()!=content:raise ValueError("content digest conflict")
    return key
def freeze(root,packet,horizon,contract_id,registered_at=None,fee_per_side=.65,slippage_per_share=.01):
    """Only prospective research dossiers, before their target. Never paper fill."""
    at=stamp(registered_at or datetime.now(timezone.utc));decision=stamp(packet["decision_at"])
    if packet.get("data_kind")!="PROSPECTIVE_RESEARCH" or packet.get("decision")!="PASS" or not 0<=(at-decision).total_seconds()<=5:raise ValueError("not a fresh prospective packet")
    h=packet["horizons"][str(horizon)];target=stamp(h["target_at"])
    if at>=target:raise ValueError("target already reached")
    c=next((c for c in h["contracts"] if c["contract_id"]==contract_id),None)
    if not c or c.get("passes_provisional_model_filters") is not True:raise ValueError("not a canonical eligible research candidate")
    q=c["quote"];ask=number(q["ask"]);qt=stamp(q["quote_at"])
    fee=number(fee_per_side);slip=number(slippage_per_share)
    if ask<=0 or not 0<=(at-qt).total_seconds()<=5 or fee<0 or slip<0:raise ValueError("invalid entry evidence")
    case={"schema":"AMEIVA_PROSPECTIVE_R1","registered_at":at.isoformat(),"decision_at":decision.isoformat(),"target_at":target.isoformat(),"symbol":packet["symbol"],"contract_id":contract_id,"horizon":str(horizon),"packet_digest":hashlib.sha256(raw(packet)).hexdigest(),"quote":q,"entry_assumption_dollars":100*(ask+slip)+fee,"fee_per_side":fee,"slippage_per_share":slip,"modeled_net_ev":number(c["modeled_net_ev"]),"joint_stress_ev":number(c["joint_stress_ev"]),"status":"REGISTERED_RESEARCH_NOT_FILLED","independent_verification":False}
    return immutable(Path(root)/"ameiva_prospective",case)
def read_cases(root):
    result=[]
    for p in sorted((Path(root)/"ameiva_prospective").glob("*.json")):
        try:
            b=p.read_bytes()
            if hashlib.sha256(b).hexdigest()!=p.stem:continue
            result.append((p.stem,json.loads(b)))
        except (OSError,ValueError):continue
    return result
def evaluate(root,observations,asof=None):
    """First eligible exact-target quote per registered contract, no midpoint or missing-exit omission."""
    at=stamp(asof or datetime.now(timezone.utc));rows=[]
    for key,c in read_cases(root):
        try:
            if stamp(c["registered_at"])>at:continue
            target=stamp(c["target_at"])
            row={"case_id":key,"symbol":c["symbol"],"contract_id":c["contract_id"],"target_at":c["target_at"],"status":"PENDING" if target>at else "MISSING_EXIT","net_hypothetical_pnl":None}
            if target<=at:
                eligible=[]
                for q in observations:
                    try:
                        if q["contract_id"]!=c["contract_id"]:continue
                        qt=stamp(q["quote_at"]);received=stamp(q["captured_at"])
                        if qt!=target or not qt<=received<=at or (received-qt).total_seconds()>5:continue
                        bid,ask,size=map(number,(q["bid"],q["ask"],q["bid_size"]))
                        if not 0<=bid<=ask or size<1 or not q.get("source_id"):continue
                        eligible.append((bid,ask,q["source_id"]))
                    except (KeyError,TypeError,ValueError):continue
                if len(set(eligible))==1:
                    bid=eligible[0][0]
                    row.update(status="RESOLVED_HYPOTHETICAL",net_hypothetical_pnl=max(0,100*(bid-c["slippage_per_share"]))-c["fee_per_side"]-c["entry_assumption_dollars"])
                elif eligible:row["status"]="AMBIGUOUS_EXIT"
            rows.append(row)
        except (KeyError,TypeError,ValueError):continue
    mature=[r for r in rows if r["status"]!="PENDING"];resolved=[r["net_hypothetical_pnl"] for r in mature if r["status"]=="RESOLVED_HYPOTHETICAL"]
    return {"status":"RESEARCH_ONLY","registered":len(rows),"mature":len(mature),"resolved":len(resolved),"unresolved":len(mature)-len(resolved),"mean_resolved_hypothetical_pnl":mean(resolved) if resolved else None,"independent_profitability_verified":False,"actual_fills":False,"rows":rows,"limitations":["No independent quote authentication or external timestamp attestation.","Resolved-only means may be biased; missing exits remain visible.","Exact target quote assumption, no fill or intraperiod path claim."]}

def report(root,at):
    p=Path(root)/"ameiva_validation_observations.json"
    try:
        if p.stat().st_size>20_000_000:raise ValueError("observation file too large")
        observations=json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(observations,list):raise ValueError("invalid observation file")
    except (OSError,ValueError):observations=[]
    return evaluate(root,observations,at)

if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser(description="Prospective research only, never a paper fill.")
    p.add_argument("--root",required=True)
    p.add_argument("--packet")
    p.add_argument("--horizon")
    p.add_argument("--contract")
    a=p.parse_args()
    if a.packet:
        if not a.horizon or not a.contract:p.error("packet registration requires horizon and contract")
        packet=json.loads(Path(a.packet).read_text(encoding="utf-8"))
        print(freeze(a.root,packet,a.horizon,a.contract))
    else:print(json.dumps(report(a.root,datetime.now(timezone.utc)),indent=2,allow_nan=False))
