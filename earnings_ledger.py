"""Append-only local earnings fact ledger, distinct from executable event labels."""
import hashlib,json,sqlite3
from event_forecast import stamp,number

def canonical(row):
    return json.dumps(row,sort_keys=True,separators=(",",":"),allow_nan=False)
def digest(row):
    return hashlib.sha256(canonical(row).encode()).hexdigest()
def validate(r):
    for key in ("issuer","cik","period","accession","source_index","source_exhibit","guidance_period","extraction"):
        if not isinstance(r.get(key),str) or not r[key].strip():raise ValueError("missing "+key)
    stamp(r["accepted_at"])
    if r["guidance_period"]==r["period"]:raise ValueError("guidance must be forward period")
    for key in ("gaap_eps","adjusted_eps","revenue_millions","gaap_guidance","adjusted_guidance","revenue_guidance_millions"):
        number(r[key])
    if r.get("market_training_eligible") is not False or r.get("historical_capture_verified") is not False or r.get("consensus") is not None:
        raise ValueError("seed facts are retrospective, not training labels")
def init(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS earnings_fact(accession TEXT PRIMARY KEY, payload TEXT NOT NULL, sha256 TEXT NOT NULL);
    CREATE TRIGGER IF NOT EXISTS no_update_earnings BEFORE UPDATE ON earnings_fact BEGIN SELECT RAISE(ABORT,'append only'); END;
    CREATE TRIGGER IF NOT EXISTS no_delete_earnings BEFORE DELETE ON earnings_fact BEGIN SELECT RAISE(ABORT,'append only'); END;
    """)
def ingest(db, rows):
    init(db)
    with db:
        for r in rows:
            validate(r)
            existing=db.execute("SELECT payload,sha256 FROM earnings_fact WHERE accession=?",(r["accession"],)).fetchone()
            pair=(canonical(r),digest(r))
            if existing is not None:
                if tuple(existing)!=pair:raise ValueError("conflicting accession")
                continue
            db.execute("INSERT INTO earnings_fact VALUES(?,?,?)",(r["accession"],*pair))
def read(db):
    rows=[]
    for accession,payload,h in db.execute("SELECT accession,payload,sha256 FROM earnings_fact ORDER BY accession"):
        r=json.loads(payload)
        if r["accession"]!=accession or digest(r)!=h:raise ValueError("ledger integrity")
        validate(r);rows.append(r)
    return rows
def guidance_comparisons(rows):
    """Match prior guidance to same issuer and fiscal period, not analyst surprise."""
    rows=list(rows)
    for r in rows:validate(r)
    out=[]
    for r in sorted(rows,key=lambda x:stamp(x["accepted_at"])):
        prior=[p for p in rows if p["issuer"]==r["issuer"] and p["cik"]==r["cik"] and p["guidance_period"]==r["period"] and stamp(p["accepted_at"])<stamp(r["accepted_at"])]
        if not prior:continue
        p=max(prior,key=lambda x:stamp(x["accepted_at"]))
        out.append(dict(period=r["period"],accession=r["accession"],prior_accession=p["accession"],actual_eps=r["adjusted_eps"],guidance_eps=p["adjusted_guidance"],difference=r["adjusted_eps"]-p["adjusted_guidance"],revenue_difference_millions=r["revenue_millions"]-p["revenue_guidance_millions"],kind="issuer_guidance_comparison",market_training_eligible=False))
    return out
