"""Assemble canonical point-in-time bundles from hash-pinned component captures.

No network, timestamp rebasing, source attestations or fabricated features.
The manifest is a producer contract, not proof of data authenticity.
"""
import hashlib
import json
from pathlib import Path
from event_forecast import event, stamp
from session_clock import EquitySessionClock
from noesis_reasoning import REQUIRED, evidence_status

MAX_BYTES=20_000_000
COMPONENTS={"query":dict,"catalyst":dict,"evidence":dict,"history":list,
            "market":dict,"contracts":list,"variance_history":list,
            "variance_panel":list,"valuation_event":dict,"valuation_market":dict,
            "scenarios":list,"valuation_contracts":list,
            "stock_intelligence":dict,"variance_decision_at":str}
REQUIRED_COMPONENTS=("query","catalyst","evidence","history","market","contracts")

def unique_object(pairs):
    result={}
    for key,value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key: "+key)
        result[key]=value
    return result

def reject_constant(value):
    raise ValueError("nonfinite JSON constant: "+value)

def finite_float(value):
    import math
    number=float(value)
    if not math.isfinite(number):
        raise ValueError("nonfinite JSON number")
    return number

def read_json(path):
    with Path(path).open("rb") as handle:
        raw=handle.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:
        raise ValueError("component exceeds size limit")
    return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_object,
                      parse_constant=reject_constant, parse_float=finite_float),hashlib.sha256(raw).hexdigest(),len(raw)

def assemble(manifest_path):
    path=Path(manifest_path).resolve()
    manifest,manifest_hash,total=read_json(path)
    if not isinstance(manifest,dict) or manifest.get("schema")!="AMEIVA_EVIDENCE_MANIFEST_R1":
        raise ValueError("invalid manifest schema")
    if manifest.get("data_kind") not in ("PROSPECTIVE_RESEARCH","HISTORICAL_RECONSTRUCTION","SYNTHETIC"):
        raise ValueError("explicit data kind required")
    references=manifest.get("components")
    if not isinstance(references,dict) or set(references)-set(COMPONENTS):
        raise ValueError("unknown component")
    missing=set(REQUIRED_COMPONENTS)-set(references)
    if missing:
        raise ValueError("missing components: "+",".join(sorted(missing)))
    bundle={"data_kind":manifest["data_kind"]}
    hashes={}
    for name,ref in sorted(references.items()):
        if not isinstance(ref,dict) or not isinstance(ref.get("file"),str):
            raise ValueError("invalid component reference: "+name)
        component=(path.parent/ref["file"]).resolve()
        if not component.is_relative_to(path.parent):
            raise ValueError("component outside manifest directory")
        value,digest,size=read_json(component)
        total+=size
        if total>MAX_BYTES:
            raise ValueError("combined component size limit")
        if digest!=ref.get("sha256"):
            raise ValueError("component hash mismatch: "+name)
        if not isinstance(value,COMPONENTS[name]):
            raise ValueError("component schema mismatch: "+name)
        bundle[name]=value
        hashes[name]=digest
    query=bundle["query"]
    decision,_=event(query)
    clock=EquitySessionClock()
    if query.get("horizon_basis")!=clock.basis:
        raise ValueError("invalid horizon basis")
    clock.end(decision,60)
    if "variance_decision_at" in bundle:
        vintage=stamp(bundle["variance_decision_at"])
        if vintage>decision:raise ValueError("future variance vintage")
    if "stock_intelligence" in bundle:
        allowed={"fundamentals","expectation_discrepancy","peer_reaction","premium_references"}
        if set(bundle["stock_intelligence"])-allowed:raise ValueError("unknown stock intelligence component")
    if bundle["market"].get("symbol")!=query["issuer"]:
        raise ValueError("market symbol mismatch")
    for key in REQUIRED:
        status=evidence_status(bundle["catalyst"].get(key),decision,
            expectation_cutoff=stamp(query["published_at"]) if key=="expectations" else None)
        if status["status"]!="METADATA_ACCEPTED":
            raise ValueError("catalyst evidence rejected: "+key)
    bundle["assembly"]={"schema":"AMEIVA_EVIDENCE_MANIFEST_R1",
                        "manifest_sha256":manifest_hash,"component_sha256":hashes,
                        "independent_authentication":False}
    return bundle
