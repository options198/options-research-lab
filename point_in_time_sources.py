"""Read-only point-in-time research adapters; no trading, paid requests or training authorization."""
import hashlib,json,math,os,re,time
from datetime import date,datetime,timedelta,timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request,urlopen

def aware(x):
    t=datetime.fromisoformat(x.replace("Z","+00:00")) if isinstance(x,str) else x
    if not isinstance(t,datetime) or t.utcoffset() is None: raise ValueError("aware timestamp required")
    return t.astimezone(timezone.utc)

def day(x):
    if not isinstance(x,str) or date.fromisoformat(x).isoformat()!=x: raise ValueError("ISO date required")
    return date.fromisoformat(x)

def digest(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()

def fetch_json(endpoint,params,headers,*,opener=urlopen):
    # Only fixed official endpoints selected by the public wrappers below.
    started=datetime.now(timezone.utc)
    try:
        with opener(Request(endpoint+("?" + urlencode(params) if params else ""),headers=headers),timeout=30) as r:
            raw=r.read(64*1024*1024+1)
    except Exception:
        # Do not propagate a URL containing a FRED key.
        raise RuntimeError("public data request failed") from None
    if len(raw)>64*1024*1024: raise ValueError("response too large")
    return dict(endpoint=endpoint,params={k:v for k,v in params.items() if k!="api_key"},
        requested_at=started.isoformat(),received_at=datetime.now(timezone.utc).isoformat(),
        raw_sha256=hashlib.sha256(raw).hexdigest(),payload=json.loads(raw),
        live_authorized=False,training_authorized=False)

def capture_sec(cik,*,agent=None,opener=urlopen):
    if not re.fullmatch(r"\d{1,10}",str(cik)): raise ValueError("invalid CIK")
    agent=agent or os.environ.get("SEC_USER_AGENT","")
    if "@" not in agent or " " not in agent: raise ValueError("organization and contact email required")
    return fetch_json("https://data.sec.gov/submissions/CIK"+str(cik).zfill(10)+".json",{},
                       {"User-Agent":agent,"Accept":"application/json"},opener=opener)

def sec_events(capture,asof):
    """Recent submissions only, not complete historical coverage.
    Acceptance is a lower bound, not verified market dissemination time.
    """
    p=capture["payload"]; t=aware(asof); recent=p["filings"]["recent"]
    keys=("accessionNumber","acceptanceDateTime","filingDate","form","primaryDocument")
    if any(not isinstance(recent[k],list) for k in keys) or len({len(recent[k]) for k in keys})!=1:
        raise ValueError("inconsistent SEC arrays")
    out=[]; seen=set()
    for acc,accepted,filed,form,doc in zip(*(recent[k] for k in keys)):
        if not re.fullmatch(r"\d{10}-\d{2}-\d{6}",acc) or acc in seen: raise ValueError("invalid accession")
        seen.add(acc); ts=aware(accepted); day(filed)
        if ts>t: continue
        out.append(dict(cik=str(p["cik"]).zfill(10),accession=acc,accepted_at=ts.isoformat(),
                        filing_date=filed,form=form,document=doc,source="SEC_EDGAR",
                        historical_capture_verified=False,market_training_eligible=False))
    return dict(records=sorted(out,key=lambda r:r["accepted_at"]),recent_only=True,
                older_file_count=len(p["filings"].get("files",[])),capture_sha256=capture["raw_sha256"])

def capture_fred(series,vintage,start,end,*,api_key=None,opener=urlopen):
    if not re.fullmatch(r"[A-Za-z0-9_]{1,80}",series): raise ValueError("invalid series")
    if not day(start)<=day(end)<=day(vintage): raise ValueError("invalid date range")
    api_key=api_key or os.environ.get("FRED_API_KEY")
    if not api_key: raise ValueError("set FRED_API_KEY securely")
    params=dict(series_id=series,realtime_start=vintage,realtime_end=vintage,
                observation_start=start,observation_end=end,output_type=1,
                file_type="json",limit=100000,offset=0,api_key=api_key)
    return fetch_json("https://api.stlouisfed.org/fred/series/observations",params,{"Accept":"application/json"},opener=opener)

def fred_observations(capture,decision_at):
    """Vintage-day granularity only. Conservative prior-calendar-day gate in ET."""
    from zoneinfo import ZoneInfo
    t=aware(decision_at).astimezone(ZoneInfo("America/New_York"))
    params=capture["params"]; v=day(params["realtime_start"])
    if params["realtime_end"]!=v.isoformat() or v>=t.date(): raise ValueError("same-day or future vintage")
    p=capture["payload"]; obs=p["observations"]
    if int(p["count"])!=len(obs) or int(p.get("offset",0))!=0: raise ValueError("incomplete vintage")
    seen=set(); out=[]
    for row in obs:
        d=day(row["date"]); lo=day(row["realtime_start"]); hi=day(row["realtime_end"])
        if d>v or not lo<=v<=hi or d in seen: raise ValueError("invalid vintage observation")
        seen.add(d); value=None if row["value"]=="." else float(row["value"])
        if value is not None and not math.isfinite(value): raise ValueError("nonfinite value")
        out.append(dict(series=params["series_id"],observation_date=d.isoformat(),vintage=v.isoformat(),
                        value=value,source="FRED_ALFRED",exact_release_time_verified=False,
                        market_training_eligible=False))
    return sorted(out,key=lambda r:r["observation_date"])

def quote_record(r,decision_at,*,max_age_seconds=60):
    """Canonical interval quote import gate, not a vendor mapping or fill.
    interval_end and quote_at must be separately established by vendor semantics;
    do not interpret a last-trade timestamp as the quote timestamp.
    """
    t=aware(decision_at); q=aware(r["quote_at"]); end=aware(r["interval_end"]); a=aware(r["available_at"])
    if not q<=end<=a<=t or not 0<max_age_seconds<=300 or (t-q).total_seconds()>max_age_seconds:
        raise ValueError("future, stale or incomplete interval")
    for k in ("source_id","contract_id","symbol","contract_definition_id","rights_record_id"):
        if not isinstance(r.get(k),str) or not r[k].strip(): raise ValueError("missing "+k)
    if r.get("timestamp_semantics_verified") is not True or r.get("standard_deliverable") is not True or r.get("multiplier")!=100:
        raise ValueError("unverified contract or timestamp semantics")
    if r.get("side") not in ("C","P") or aware(r["expires_at"])<=t: raise ValueError("invalid contract")
    b,ask,bs,az,k=[float(r[x]) for x in ("bid","ask","bid_size","ask_size","strike")]
    if not all(math.isfinite(x) for x in (b,ask,bs,az,k)) or not 0<=b<=ask or ask<=0 or min(bs,az,k)<=0 or not bs.is_integer() or not az.is_integer(): raise ValueError("invalid quote")
    return dict(r,quote_age_seconds=(t-q).total_seconds(),spread=(ask-b),
                market_training_eligible=False,live_authorized=False,execution_verified=False)

def save_capture(path,capture):
    # Never overwrite a capture; hash normalized envelope separately from raw payload hash.
    p=Path(path); p.parent.mkdir(parents=True,exist_ok=True)
    with p.open("x",encoding="utf-8") as f: json.dump(dict(capture=capture,envelope_sha256=digest(capture)),f,indent=2,allow_nan=False)
