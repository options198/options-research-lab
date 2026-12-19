"""Official daily U.S. Treasury observations. No intraday or inferred release timestamps."""
from datetime import datetime, timezone, timedelta, date
from zoneinfo import ZoneInfo
from hashlib import sha256
from math import isfinite
from pathlib import Path
from urllib.request import Request, urlopen
import json
import os
import tempfile
import xml.etree.ElementTree as ET

FEED="https://home.treasury.gov/resource-center/data-chart-center/interest-rates/pages/xml?data=daily_treasury_yield_curve&field_tdr_date_value_month="
TENORS={"BC_1MONTH":"1m","BC_3MONTH":"3m","BC_6MONTH":"6m","BC_1YEAR":"1y","BC_2YEAR":"2y","BC_5YEAR":"5y","BC_10YEAR":"10y","BC_30YEAR":"30y"}
LIMIT=1_000_000
NY=ZoneInfo("America/New_York")

def stamp(at):
    if at.utcoffset() is None:raise ValueError("timezone required")
    return at.astimezone(timezone.utc)

def fetch(url):
    with urlopen(Request(url,headers={"User-Agent":"AstronautOptionsIntelligence/1.0 (private research)","Accept":"application/xml"}),timeout=15) as response:
        if not response.geturl().startswith("https://home.treasury.gov/"):raise ValueError("unexpected redirect")
        raw=response.read(LIMIT+1)
    if len(raw)>LIMIT:raise ValueError("oversize Treasury response")
    return raw

def parse(raw,received_at,month):
    received_at=stamp(received_at)
    if len(raw)>LIMIT or b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():raise ValueError("unsafe XML")
    root=ET.fromstring(raw)
    if root.tag.rsplit("}",1)[-1]!="feed":raise ValueError("not an Atom feed")
    rows={}
    for props in root.iter():
        if props.tag.rsplit("}",1)[-1]!="properties":continue
        fields={child.tag.rsplit("}",1)[-1]:child.text for child in props}
        try:d=date.fromisoformat(fields["NEW_DATE"][:10])
        except (KeyError,ValueError,TypeError):raise ValueError("invalid effective date")
        if d.strftime("%Y%m")!=month or d>received_at.astimezone(NY).date():raise ValueError("unexpected effective date")
        yields={}
        for key,tenor in TENORS.items():
            if fields.get(key) is None:continue
            try:v=float(fields[key])
            except (ValueError,TypeError):raise ValueError("invalid yield")
            if not isfinite(v) or not -10<=v<=100:raise ValueError("invalid yield")
            yields[tenor]=v
        if not all(k in yields for k in ("2y","5y","10y","30y")):continue
        payload={"effective_date":d.isoformat(),"yield_percent":yields}
        if d in rows and rows[d]!=payload:raise ValueError("conflicting duplicate curve")
        rows[d]=payload
    return [rows[d] for d in sorted(rows)]

def save_receipt(root,record):
    data=json.dumps(record,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
    digest=sha256(data).hexdigest()
    folder=Path(root)/"astronaut_treasury_receipts";folder.mkdir(parents=True,exist_ok=True)
    tmp=None
    try:
        with tempfile.NamedTemporaryFile(dir=folder,delete=False) as f:
            tmp=Path(f.name);f.write(data);f.flush();os.fsync(f.fileno())
        try:os.link(tmp,folder/(digest+".json"))
        except FileExistsError:pass
    finally:
        if tmp:tmp.unlink(missing_ok=True)
    return digest

def cycle(root,transport=None,clock=None):
    clock=clock or (lambda:datetime.now(timezone.utc))
    transport=transport or fetch
    at=stamp(clock());day=at.astimezone(NY).date()
    months=[day.strftime("%Y%m")]
    if day.day<=7:months.append((day.replace(day=1)-timedelta(days=1)).strftime("%Y%m"))
    records=[]
    for month in months:
        url=FEED+month;raw=transport(url);received=stamp(clock())
        rows=parse(raw,received,month)
        if not rows:continue
        record={"schema":"ASTRONAUT_TREASURY_DAILY_V1","source_url":url,"received_at":received.isoformat(),
                "published_at":None,"known_at":received.isoformat(),"raw_sha256":sha256(raw).hexdigest(),
                "frequency":"DAILY","intraday":False,"rows":rows}
        receipt=save_receipt(root,record)
        records.append(dict(record,receipt_id=receipt))
    if not records:return {"status":"NO_COMPLETE_CURVE","intraday":False,"execution_authorized":False}
    best=max(records,key=lambda r:r["rows"][-1]["effective_date"]);row=best["rows"][-1]
    return {"status":"OFFICIAL_DAILY_OBSERVED","latest":row,"received_at":best["received_at"],
            "published_at":None,"known_at":best["known_at"],"source_url":best["source_url"],"receipt_id":best["receipt_id"],
            "raw_sha256":best["raw_sha256"],"frequency":"DAILY","intraday":False,
            "limitation":"Effective date is not publication time. First observed locally; not an intraday market yield.",
            "decision":"PASS","execution_authorized":False}
