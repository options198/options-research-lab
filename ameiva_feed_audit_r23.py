"""Persist bounded observation coverage, including zero observations and missing inputs."""
import hashlib,json,os,tempfile
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path

def cycle(root,*,at=None,market_reader=None,contract_reader=None,stream_reader=None,session_reader=None,provider_status=None):
    at=at or datetime.now(timezone.utc)
    if at.utcoffset() is None:raise ValueError("timezone required")
    if market_reader is None or contract_reader is None:
        from noesis_workspace import local_market,local_contracts
        market_reader=market_reader or local_market;contract_reader=contract_reader or local_contracts
    if stream_reader is None:
        from ameiva_stream_status import read
        stream_reader=read
    if session_reader is None:
        from ameiva_integrity import session_class
        session_reader=session_class
    market=market_reader(root,at);contracts=contract_reader(root,at);stream=stream_reader(root,at)
    rows=contracts.get("rows",[]);missing=Counter();invalid=Counter()
    for r in rows:
        quality=r.get("quote_integrity") or {}
        missing.update(set(quality.get("missing_fields") or []))
        invalid.update(set(quality.get("invalid_fields") or []))
    payload=dict(schema="AMEIVA_FEED_AUDIT_R23",at=at.astimezone(timezone.utc).isoformat(),session=session_reader(at),
        stock_observations=len(market.get("rows",[])),fresh_regular=market.get("fresh_regular_count",0),
        stock_status=market.get("status"),option_observations=len(rows),
        option_metadata_valid=contracts.get("quote_metadata_valid_count",0),option_status=contracts.get("status"),
        option_rejection_counts=dict(Counter(r.get("status","UNKNOWN") for r in rows)),
        missing_fields=dict(missing),invalid_fields=dict(invalid),
        stream_status=stream.get("status"),stream_observations=len(stream.get("quotes",[])),
        recent_reported_opra=sum(q.get("status")=="RECENT_REPORTED_OPRA_UNVERIFIED" for q in stream.get("quotes",[])),
        provider_workers={k:{"state":v.get("state"),"error":v.get("error"),"status":(v.get("result") or {}).get("status") if isinstance(v.get("result"),dict) else None}
        for k,v in (provider_status or {}).items() if k in ("market","moomoo_raw","option_stream","vendor_chain")},
        decision="PASS",execution_authorized=False,independent_authentication=False,
        limitation="Minute-level coverage and quote-quality audit, not per-tick model decisions or complete alert capture.")
    raw=json.dumps(payload,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
    digest=hashlib.sha256(raw).hexdigest()
    folder=Path(root)/"ameiva_feed_audit";folder.mkdir(parents=True,exist_ok=True)
    target=folder/(digest+".json");tmp=None
    try:
        with tempfile.NamedTemporaryFile(dir=folder,delete=False) as f:
            tmp=Path(f.name);f.write(raw);f.flush();os.fsync(f.fileno())
        try:os.link(tmp,target)
        except FileExistsError:pass
    finally:
        if tmp:tmp.unlink(missing_ok=True)
    return dict(payload,status="COVERAGE_RECORDED",journal_id=digest)
