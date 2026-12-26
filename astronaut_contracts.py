"""Versioned one-contract replay. Never turn underlying returns into option prices."""
from datetime import datetime,timezone
from decimal import Decimal as D, ROUND_CEILING
import json
import math
import re

from astronaut_opend import NY
from astronaut_overnight import atomic_report

REPORT = "moomoo-contract-first100.json"
CENT = D(".01")
FEES = dict(commission="0",contract="0",orf=".0122",occ=".025",cat=".0003",
            taf="0",sec=".0000206",sec_min=".01")


def cost(entry,exit):
    """Moomoo US regular retail equity/ETF options, one standard contract."""
    b,a = D(str(entry["bid"])),D(str(entry["ask"]))
    x,y = D(str(exit["bid"])),D(str(exit["ask"]))
    f = {k:D(v) for k,v in FEES.items()}
    def cents(n):
        return n.quantize(CENT,rounding=ROUND_CEILING)
    leg = cents(sum(f[k] for k in ("orf","occ","cat","commission","contract")))
    sec = cents(max(f["sec_min"],x*100*f["sec"]))
    fees = 2*leg+sec+f["taf"]
    gross = (x-a)*100
    net = gross-fees
    return dict(gross_usd=float(gross),fees_usd=float(fees),sec_usd=float(sec),
                spread_vs_mid_usd=float((a-b+y-x)*50),net_usd=float(net),
                return_pct=float(100*net/(a*100+leg)))


def quote(db,day,code,target):
    # First valid observable two-sided book AFTER the decision; no mid/last substitutes.
    rows = db.execute("""SELECT received,bt,at,bid,ask,bs,az FROM books
        WHERE day=? AND code=? AND received>=? AND received<=? ORDER BY received""",
        (day,code,target,target+5))
    for rx,bt,at,b,a,bs,az in rows:
        if (all(v is not None and math.isfinite(v) for v in (bt,at,b,a,bs,az))
                and 0<b<a and min(bs,az)>=1 and rx-5<=min(bt,at)<=max(bt,at)<=rx):
            return dict(received=rx,bid_time=bt,ask_time=at,bid=b,ask=a,bid_size=bs,ask_size=az)
    return None


def price_event(db,e):
    if e["status"] in ("INVALIDATED","NO_RETEST","GAP_PASS"):
        return dict(state="PASS")
    if e["status"]!="ENTERED":
        return dict(state="AWAITING_OUTCOME")
    day,code = e["date"],e["contract"]
    match = re.fullmatch(r"US\.([A-Z]+)(\d{6})C(\d+)",code)
    if not match or match[1]!=e["symbol"] or match[2]<day[2:].replace("-",""):
        return dict(state="INVALID_CONTRACT")
    opened = datetime.fromisoformat(day+"T09:30:00").replace(tzinfo=NY).timestamp()
    t0 = opened+60*e["entry_minute"]
    # Intrabar high/low are only known at bar close. No retroactive intrabar fill.
    t1 = opened+60*(e["exit_minute"]+1)
    if t1<=t0 or e["entry_minute"]<=e["minute"]:
        return dict(state="INVALID_TIMING")
    meta = db.execute("""SELECT multiplier,strike FROM contract_specs
        WHERE day=? AND code=? AND received<=? ORDER BY received DESC LIMIT 1""",
        (day,code,t0)).fetchone()
    if not meta or meta[0]!=100 or abs(meta[1]*1000-int(match[3]))>.01:
        return dict(state="UNVERIFIED_TERMS")
    buy = quote(db,day,code,t0)
    sell = quote(db,day,code,t1)
    detail = dict(entry_target=t0,exit_target=t1,entry_book=buy,exit_book=sell)
    if buy is None or sell is None:
        return dict(detail,state="MISSING_ENTRY" if buy is None else "MISSING_EXIT")
    return dict(detail,state="PRICED",**cost(buy,sell))


def contract_report(db,root,original):
    frozen = db.execute("SELECT report FROM frozen WHERE id=2").fetchone()
    if frozen:
        result = json.loads(frozen[0])
    else:
        ledger = [dict(e,option=price_event(db,e)) for e in original["ledger"]]
        priced = [r["option"] for r in ledger if r["option"]["state"]=="PRICED"]
        missing = sum(r["option"]["state"] not in ("PRICED","PASS") for r in ledger)
        complete = original["complete"] and not missing and bool(priced)
        result = dict(study="selected-call-books-v2",research_only=True,execution_authorized=False,
            generated=datetime.now(timezone.utc).isoformat(),fee_model=FEES,quantity=1,
            count=len(ledger),entries=original["entries"],priced=len(priced),
            passes=sum(r["option"]["state"]=="PASS" for r in ledger),
            missing=missing,complete=complete,ledger=ledger,
            wins=sum(p["net_usd"]>0 for p in priced),
            net_usd=round(sum(p["net_usd"] for p in priced),2) if complete else None,
            priced_subset_usd=round(sum(p["net_usd"] for p in priced),2) if priced else None,
            fees_usd=round(sum(p["fees_usd"] for p in priced),2),
            spread_vs_mid_usd=round(sum(p["spread_vs_mid_usd"] for p in priced),2))
        if complete:
            with db:
                db.execute("INSERT OR IGNORE INTO frozen VALUES(2,?)",(json.dumps(result),))
    atomic_report(root/REPORT,result)
    return result
