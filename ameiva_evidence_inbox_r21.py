"""Prepare validated manifest from a producer's explicitly published typed components.

No generated values, no timestamp rebasing, no claim that a local producer is authentic.
The inbox is optional; all required component files and a producer marker must exist.
"""
import hashlib,json,os,tempfile
from pathlib import Path
from ameiva_evidence_assembly import COMPONENTS,REQUIRED_COMPONENTS,assemble,read_json,MAX_BYTES

def prepare(directory):
    folder=Path(directory).resolve()
    marker=folder/"producer.json"
    if not marker.is_file():return {"status":"WAITING_FOR_PRODUCER","missing":list(REQUIRED_COMPONENTS)}
    declaration,marker_hash,_=read_json(marker)
    if declaration.get("schema")!="AMEIVA_COMPONENT_PRODUCER_R21" or declaration.get("data_kind")!="PROSPECTIVE_RESEARCH":raise ValueError("prospective producer marker required")
    refs=declaration.get("components")
    if not isinstance(refs,dict) or set(refs)-set(COMPONENTS):raise ValueError("invalid producer components")
    missing=sorted(set(REQUIRED_COMPONENTS)-set(refs))
    if missing:return {"status":"WAITING_FOR_COMPONENTS","missing":missing}
    manifest={"schema":"AMEIVA_EVIDENCE_MANIFEST_R1","data_kind":"PROSPECTIVE_RESEARCH","components":{}}
    total=0
    for name,expected in sorted(refs.items()):
        path=folder/(name+".json")
        if not path.is_file():return {"status":"WAITING_FOR_COMPONENT_FILE","missing":[name]}
        value,digest,n=read_json(path);total+=n
        if total>MAX_BYTES or not isinstance(value,COMPONENTS[name]) or expected!=digest:raise ValueError("component type, size or digest mismatch: "+name)
        manifest["components"][name]={"file":path.name,"sha256":digest}
    raw=json.dumps(manifest,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
    destination=folder/"current_manifest.json";tmp=None
    try:
        with tempfile.NamedTemporaryFile(mode="wb",dir=folder,delete=False) as f:
            tmp=Path(f.name);f.write(raw)
        # Validate before publication. Do not publish if producer changed mid-read.
        bundle=assemble(tmp)
        if read_json(marker)[1]!=marker_hash:raise ValueError("producer changed during assembly")
        if destination.is_file() and destination.read_bytes()==raw:
            return {"status":"UNCHANGED_ASSEMBLED_UNVERIFIED","components":len(refs)}
        os.replace(tmp,destination)
        return {"status":"ASSEMBLED_UNVERIFIED","components":len(refs),"decision_at":bundle["query"]["decision_at"]}
    finally:
        if tmp is not None:tmp.unlink(missing_ok=True)

def cycle(root):
    folder=Path(root)/"ameiva_evidence_inbox"
    try:return prepare(folder)
    except (OSError,ValueError,TypeError,KeyError,AttributeError,OverflowError):return {"status":"PRODUCER_OR_COMPONENT_REJECTED","missing":[]}
