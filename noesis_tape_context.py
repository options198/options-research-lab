"""Local descriptive evidence synthesis. Does not replace canonical catalyst reasoning."""
from noesis_chart_intelligence import analyze,timestamp
from statistics import median
import math

def num(v):
    try:
        x=float(v)
        return x if math.isfinite(x) else None
    except (TypeError,ValueError):return None

def summarize(market,context,contracts,at):
    rows={r["ticker"]:r for r in market.get("rows",[]) if r.get("fresh") and r.get("sector")!="MACRO"}
    groups={}
    for r in rows.values():
        if r["sector"]!="MARKET":groups.setdefault(r["sector"],[]).append(r)
    breadth=[]
    for sector,rs in sorted(groups.items()):
        changes=[x for r in rs if (x:=num(r.get("change"))) is not None]
        valid=[(p,v) for r in rs if (p:=num(r.get("price"))) is not None and (v:=num(r.get("vwap_est"))) is not None and v>0]
        breadth.append(dict(sector=sector,observed=len(rs),positive=sum(x>0 for x in changes),median_change_pct=median(changes) if changes else None,above_vwap=sum(p>v for p,v in valid),vwap_eligible=len(valid)))
    charts={}
    for sym,c in context.get("charts",{}).items():
        try:charts[sym]=analyze(c.get("bars",[]),at)
        except (KeyError,TypeError,ValueError,OverflowError):charts[sym]={"status":"PASS","reason":"invalid chart input","bars":[]}
    theses=[]
    for sym,r in sorted(rows.items()):
        if r["sector"]=="MARKET":continue
        c=charts.get(sym,{})
        hist=context.get("symbols",{}).get(sym,{}) if context.get("status")=="DESCRIPTIVE_UNVERIFIED" else {}
        bench="SMH" if r["sector"] in ("SEMIS","SEMI_EQUIPMENT") or sym in ("NVDA","AVGO") else "QQQ"
        b=rows.get(bench);rs=None
        if b and b["bar_at"]==r["bar_at"]:
            x,y=num(r["change"]),num(b["change"])
            if x is not None and y is not None:rs=x-y
        d=r.get("signal");contradictions=[]
        if d in ("BULLISH_WATCH","BEARISH_WATCH"):
            if rs is not None and ((d=="BULLISH_WATCH" and rs<=0) or (d=="BEARISH_WATCH" and rs>=0)):contradictions.append("benchmark relative performance disagrees")
            if c.get("status")=="DESCRIPTIVE" and c.get("structure")!=("ABOVE_RANGE_AND_VWAP" if d=="BULLISH_WATCH" else "BELOW_RANGE_AND_VWAP"):contradictions.append("five-minute chart structure disagrees")
        missing=["verified quotes","point-in-time expectations and catalyst surprise","validated historical analogs and calibrated probabilities"]
        if not hist:missing.append("fresh historical context")
        if c.get("status")!="DESCRIPTIVE":missing.append("fresh contiguous five-minute bars")
        if rs is None:missing.append("aligned benchmark")
        if not contracts.get("report_recent"):missing.append("recent options report")
        theses.append(dict(ticker=sym,screen=d,benchmark=bench,relative_daily_pp=rs,chart_structure=c.get("structure"),historical_20d_pct=hist.get("returns_pct",{}).get("20"),headlines_reported=len(hist.get("headlines",[])),contradictions=contradictions,missing=missing,decision="PASS",expected_value=None))
    return {"status":"DESCRIPTIVE_RESEARCH_ONLY","sector_breadth":breadth,"charts":charts,"theses":theses,"execution_authorized":False}
